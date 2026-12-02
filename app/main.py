"""SapaWarung HTTP + WebSocket server.

Twilio flow: a caller dials the Twilio number -> Twilio fetches POST /twiml
-> TwiML connects a ConversationRelay WebSocket to /ws -> caller speech is
transcribed by Twilio and arrives as ``prompt`` messages -> Gemini
(with real order tools) replies -> Twilio speaks the reply in id-ID.

Run: ``uvicorn app.main:app --host 0.0.0.0 --port 8080``
"""

import json
import logging
from xml.sax.saxutils import escape

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, Response

from . import agent as agent_mod
from .config import Config, config as default_config
from .sms import build_sms_sender
from .store import OrderStore
from .tools import WarungTools

logger = logging.getLogger("sapawarung")


def build_twiml(ws_url: str, cfg: Config) -> str:
    """TwiML that hands the call to ConversationRelay (Google TTS, id-ID)."""
    greeting = escape(agent_mod.WELCOME_GREETING)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<Response>\n"
        "<Connect>\n"
        f'<ConversationRelay url="{escape(ws_url)}" '
        f'welcomeGreeting="{greeting}" '
        f'ttsProvider="{escape(cfg.tts_provider)}" '
        f'voice="{escape(cfg.tts_voice)}" '
        f'language="{escape(cfg.tts_language)}" />\n'
        "</Connect>\n"
        "</Response>"
    )


def create_app(
    cfg: Config | None = None,
    store: OrderStore | None = None,
    tools: WarungTools | None = None,
    chat_factory=None,
) -> FastAPI:
    """App factory (dependencies injectable for tests)."""
    cfg = cfg or default_config
    store = store or OrderStore(cfg.database_path)
    tools = tools or WarungTools(store, build_sms_sender(cfg))
    chat_factory = chat_factory or agent_mod.make_chat_factory(cfg, tools)

    app = FastAPI(title="SapaWarung", version="0.1.0")
    sessions: dict[str, dict] = {}

    @app.get("/health")
    async def health():
        return {
            "status": "ok",
            "warung": cfg.warung_name,
            "gemini_configured": cfg.has_google_key,
            "sms_configured": cfg.has_twilio,
            "model": cfg.gemini_model,
            "tts": f"{cfg.tts_provider}/{cfg.tts_language}/{cfg.tts_voice}",
        }

    @app.post("/twiml")
    async def twiml_endpoint(request: Request):
        host = request.headers.get("host") or request.url.hostname or "localhost"
        ws_url = cfg.ws_url(request_host=host)
        return Response(content=build_twiml(ws_url, cfg), media_type="text/xml")

    @app.get("/orders")
    async def list_orders(limit: int = 20):
        return {"orders": store.list_orders(limit=limit)}

    @app.get("/orders/{code}")
    async def get_order(code: str):
        order = store.get_order(code)
        if order is None:
            return JSONResponse({"error": f"Pesanan {code} tidak ditemukan."}, 404)
        return order

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket):
        await websocket.accept()
        call_sid: str | None = None
        chat = None
        caller_phone: str | None = None
        try:
            while True:
                data = await websocket.receive_text()
                try:
                    message = json.loads(data)
                except json.JSONDecodeError:
                    logger.warning("Non-JSON message on /ws: %r", data[:200])
                    continue
                msg_type = message.get("type")

                if msg_type == "setup":
                    call_sid = message.get("callSid")
                    caller_phone = message.get("from") or message.get("caller")
                    logger.info("Setup for call: %s from %s", call_sid, caller_phone)
                    if call_sid:
                        try:
                            chat = chat_factory(call_sid, caller_phone)
                        except Exception:  # noqa: BLE001 - degraded, never crash
                            logger.exception("Could not build chat for %s", call_sid)
                            chat = None
                        sessions[call_sid] = {
                            "chat": chat,
                            "caller_phone": caller_phone,
                        }

                elif msg_type == "prompt":
                    if not call_sid or call_sid not in sessions:
                        logger.warning("Prompt for unknown call: %s", call_sid)
                        continue
                    user_prompt = message.get("voicePrompt", "")
                    logger.info("Prompt (%s): %s", call_sid, user_prompt)
                    session = sessions[call_sid]
                    chat = session.get("chat")
                    if chat is None:
                        reply = agent_mod.DEGRADED_REPLY
                    else:
                        try:
                            reply = agent_mod.run_turn(chat, tools, user_prompt)
                        except Exception:  # noqa: BLE001 - keep the call alive
                            logger.exception("run_turn failed for %s", call_sid)
                            reply = agent_mod.DEGRADED_REPLY
                    await websocket.send_text(
                        json.dumps({"type": "text", "token": reply, "last": True})
                    )
                    logger.info("Reply (%s): %s", call_sid, reply)

                elif msg_type == "interrupt":
                    logger.info("Interruption on call %s (non-streaming reply).", call_sid)

                elif msg_type == "dtmf":
                    logger.info("DTMF on call %s: %s", call_sid, message.get("digits"))

                else:
                    logger.info("Unknown message type on /ws: %s", msg_type)
        except WebSocketDisconnect:
            logger.info("WebSocket closed for call %s", call_sid)
            if call_sid and call_sid in sessions:
                sessions.pop(call_sid)

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=default_config.port)

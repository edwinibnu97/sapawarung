"""Tests for the FastAPI app: /health, /twiml, /orders, and the /ws flow.

No credentials, no network. The Gemini chat is stubbed or absent.
"""

import json

import pytest
from fastapi.testclient import TestClient

from app.main import build_twiml, create_app
from app.sms import FakeSmsSender
from app.store import OrderStore
from app.tools import WarungTools
from app import agent as agent_mod


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("TWILIO_ACCOUNT_SID", raising=False)
    store = OrderStore(str(tmp_path / "orders.db"))
    tools = WarungTools(store, FakeSmsSender())
    app = create_app(store=store, tools=tools)
    return TestClient(app), store, tools


def test_health_reports_unconfigured_gracefully(client):
    test_client, _, _ = client
    resp = test_client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["gemini_configured"] is False
    assert body["sms_configured"] is False
    assert "id-ID" in body["tts"]


def test_twiml_returns_conversation_relay_id_id(client):
    test_client, _, _ = client
    resp = test_client.post("/twiml")
    assert resp.status_code == 200
    assert "text/xml" in resp.headers["content-type"]
    body = resp.text
    assert "<ConversationRelay" in body
    assert 'language="id-ID"' in body
    assert 'ttsProvider="Google"' in body
    assert "Warung Sapa" in body
    assert "wss://" in body and "/ws" in body


def test_build_twiml_uses_public_base_url():
    from app.config import Config

    class Cfg(Config):
        @property
        def public_base_url(self):
            return "abc123.ngrok-free.app"

    xml = build_twiml("wss://abc123.ngrok-free.app/ws", Cfg())
    assert 'url="wss://abc123.ngrok-free.app/ws"' in xml


def test_orders_endpoints(client):
    test_client, store, _ = client
    assert test_client.get("/orders").json() == {"orders": []}
    assert test_client.get("/orders/SW-0001").status_code == 404
    store.create_order(
        "Budi",
        "+6281234567890",
        "Jl. Merdeka 10",
        [{"nama_menu": "Es Teh Manis", "jumlah": 2}],
    )
    orders = test_client.get("/orders").json()["orders"]
    assert len(orders) == 1 and orders[0]["code"] == "SW-0001"
    assert orders[0]["total_idr"] == 10000
    one = test_client.get("/orders/sw-0001").json()
    assert one["customer_name"] == "Budi"


class StubChat:
    def __init__(self, reply):
        self.reply = reply
        self.sent = []

    def send_message(self, message):
        self.sent.append(message)
        return _StubResponse(self.reply)


class _StubResponse:
    def __init__(self, text):
        self.text = text
        self.function_calls = None


def test_ws_degraded_without_api_key(client):
    test_client, _, _ = client
    with test_client.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "setup", "callSid": "CA123", "from": "+6281234567890"}))
        ws.send_text(json.dumps({"type": "prompt", "voicePrompt": "halo"}))
        reply = json.loads(ws.receive_text())
        assert reply["type"] == "text"
        assert reply["last"] is True
        assert "Maaf Kak" in reply["token"]


def test_ws_with_stubbed_chat(tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    store = OrderStore(str(tmp_path / "orders.db"))
    tools = WarungTools(store, FakeSmsSender())
    stub = StubChat("Halo Kak, mau pesan apa?")
    app = create_app(
        store=store, tools=tools, chat_factory=lambda sid, phone: stub
    )
    test_client = TestClient(app)
    with test_client.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "setup", "callSid": "CA999"}))
        ws.send_text(
            json.dumps({"type": "prompt", "voicePrompt": "halo, ada menu apa?"})
        )
        reply = json.loads(ws.receive_text())
        assert reply["token"] == "Halo Kak, mau pesan apa?"
        assert stub.sent == ["halo, ada menu apa?"]
        ws.send_text(json.dumps({"type": "interrupt"}))

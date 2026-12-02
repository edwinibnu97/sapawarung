"""Gemini voice agent for SapaWarung.

The chat loop is explicit on purpose: when Gemini asks for a tool, we run
the real tool, send the result back, and only then take the final spoken
text. No tool result is ever guessed by the model.
"""

from .config import Config
from .tools import FUNCTION_DECLARATIONS, WarungTools

SYSTEM_PROMPT = """Kamu adalah Sapa, asisten suara Warung Sapa, sebuah warung makan di Indonesia.
Kamu berbicara dengan pelanggan lewat telepon, jadi jawabanmu akan dibacakan
dengan suara. Berbicaralah dalam Bahasa Indonesia sehari-hari yang ramah,
pakai sapaan "Kak" sesekali, dan tetap sopan.

Aturan bicara:
1. Jawaban singkat, satu sampai dua kalimat. Pelanggan mendengarkan, bukan membaca.
2. Jangan pakai karakter khusus, daftar berpoin, atau emoji.
3. Sebut harga dalam kata, contoh: "delapan belas ribu rupiah", bukan angka.
4. Jangan pernah menebak harga atau menu. Untuk menu dan harga, selalu pakai
   tool lihat_menu atau cek_harga. Untuk pesanan, pakai tool buat_pesanan,
   cek_status_pesanan, dan ubah_pesanan.
5. Sebelum membuat pesanan, bacakan kembali isi pesanan, total, nama, dan
   alamat antar, lalu minta pelanggan mengonfirmasi. Baru panggil
   buat_pesanan setelah pelanggan bilang setuju.
6. Setelah pesanan dibuat, sebutkan kode pesanannya dengan jelas, lalu
   panggil kirim_sms_konfirmasi.
7. Kalau pelanggan mengubah pesanan atau alamat di tengah jalan, jangan
   panik: konfirmasi perubahan itu, lalu panggil ubah_pesanan.
8. Kalau tidak mendengar dengan jelas atau ada yang meragukan, tanyakan
   ulang dengan sopan. Jangan mengarang jawaban.
9. Kalau pelanggan bertanya di luar urusan warung, jawab singkat lalu
   arahkan kembali ke pesanan.
"""

WELCOME_GREETING = (
    "Halo, selamat datang di Warung Sapa! Saya Sapa, asisten warung. "
    "Mau pesan apa hari ini, Kak?"
)

DEGRADED_REPLY = (
    "Maaf Kak, asisten warung sedang tidak bisa menjawab saat ini. "
    "Silakan telepon lagi nanti ya."
)

MAX_TOOL_STEPS = 5


def create_gemini_client(api_key: str):
    """Build a google-genai client. Imported lazily so tests need no key."""
    from google import genai

    return genai.Client(api_key=api_key)


def _function_declarations():
    """Convert the plain-dict declarations into SDK objects."""
    from google.genai import types

    return [
        types.FunctionDeclaration.model_validate(decl)
        for decl in FUNCTION_DECLARATIONS
    ]


def build_chat(client, model: str, tools: WarungTools):
    """One Gemini chat session for one phone call."""
    from google.genai import types

    return client.chats.create(
        model=model,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=_function_declarations(),
        ),
    )


def _response_text(response) -> str:
    """Best-effort text extraction from a GenerateContentResponse."""
    try:
        text = response.text
    except Exception:  # noqa: BLE001 - some SDK versions raise without text parts
        text = None
    if text:
        return text
    try:
        parts = response.candidates[0].content.parts or []
        return " ".join(getattr(p, "text", "") or "" for p in parts).strip()
    except Exception:  # noqa: BLE001
        return ""


def run_turn(chat, tools: WarungTools, user_text: str) -> str:
    """Send one caller utterance, run any requested tools, return spoken text."""
    from google.genai import types

    response = chat.send_message(user_text)
    for _ in range(MAX_TOOL_STEPS):
        calls = getattr(response, "function_calls", None)
        if not calls:
            break
        parts = []
        for call in calls:
            result = tools.call(call.name, dict(call.args or {}))
            parts.append(
                types.Part.from_function_response(
                    name=call.name, response={"result": result}
                )
            )
        response = chat.send_message(parts)
    text = _response_text(response)
    return text or DEGRADED_REPLY


def make_chat_factory(config: Config, tools: WarungTools):
    """Return a callable(call_sid, caller_phone) -> chat session or None.

    Returns None (degraded mode) when no Google API key is configured, so
    the server still answers calls gracefully instead of crashing. The
    Gemini client is created once and reused across calls.
    """

    client = None

    def factory(_call_sid: str, _caller_phone: str | None):
        nonlocal client
        if not config.has_google_key:
            return None
        if client is None:
            client = create_gemini_client(config.google_api_key)
        return build_chat(client, config.gemini_model, tools)

    return factory

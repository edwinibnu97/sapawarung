# SapaWarung — Indonesian warung ordering hotline (voice AI)

**Twilio Voice AI Hackathon 2027 — Track 1 (Voice AI Agent).**

A customer calls a phone number and talks — in Bahasa Indonesia — to an AI
assistant that takes food orders for a small Indonesian warung (street-food
stall): it reads the menu, checks prices, confirms the delivery address,
creates the order, and sends an SMS confirmation. No staff needs to pick up.

Built with [Twilio ConversationRelay](https://www.twilio.com/en-us/products/conversational-ai/conversationrelay)
(STT / TTS / turn-taking) + [Google Gemini 2.5 Flash](https://ai.google.dev/)
(function calling) + Python/FastAPI + SQLite. All credentials come from
environment variables; the demo runs on free tiers only.

## How it works

```
Caller -> Twilio number -> POST /twiml
  -> <ConversationRelay> WebSocket /ws -> Gemini 2.5 Flash + tools
  -> spoken reply in id-ID (Google TTS) -> caller
  -> SMS confirmation via Twilio REST API
```

Real tools (no guessed prices, no fake orders):

| Tool | What it does |
|---|---|
| `lihat_menu` | Lists the warung menu with prices |
| `cek_harga` | Price of one dish |
| `buat_pesanan` | Creates an order (total computed server-side) |
| `cek_status_pesanan` | Order status by code, e.g. `SW-0001` |
| `ubah_pesanan` | Replaces the items of a still-new order |
| `kirim_sms_konfirmasi` | Sends the SMS confirmation via Twilio |

Orders live in a local SQLite file (`data/orders.db`). The agent confirms
the order, total, name and address out loud before creating it, and reads
the order code back so the customer can track it.

## Demo call (2 minutes)

1. Customer calls and hears: *"Halo, selamat datang di Warung Sapa! ..."*
2. "Ada menu apa saja?" — the agent reads the menu.
3. "Saya mau dua Nasi Goreng Spesial dan satu Es Teh Manis, berapa totalnya?"
4. The agent confirms the items, total, name and address, then creates
   order `SW-0001` and sends an SMS confirmation.
5. "Tolong ubah es tehnya jadi es jeruk" — the agent updates the order.

## Run it

```bash
cp .env.example .env   # fill in GOOGLE_API_KEY + Twilio credentials
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8080
```

Expose it publicly (dev) with ngrok, then point the Twilio number's voice
webhook at `https://<your-host>/twiml` and call the number.

```bash
ngrok http 8080
```

Tests (no credentials needed):

```bash
pytest -q
```

## Endpoints

| Route | Purpose |
|---|---|
| `GET /health` | Status + which credentials are configured |
| `POST /twiml` | TwiML that connects the call to ConversationRelay |
| `GET /orders` | Recent orders (JSON, for the demo dashboard) |
| `GET /orders/{code}` | One order, e.g. `SW-0001` |
| `WS /ws` | ConversationRelay WebSocket (`setup` / `prompt` / `interrupt`) |

## Configuration

See `.env.example`. Only `GOOGLE_API_KEY` is required for the voice agent;
without it the server still answers calls with a graceful message. Twilio
credentials are required for SMS; without them the agent reads the order
code out loud instead.

## License

MIT — see [LICENSE](LICENSE).

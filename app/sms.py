"""SMS sending for SapaWarung via Twilio.

The Twilio client is imported lazily, only when credentials exist, so the
app and its tests run fine without Twilio installed or configured.
"""

from .config import Config


class TwilioSmsSender:
    """Real sender backed by the Twilio REST API."""

    def __init__(self, account_sid: str, auth_token: str, from_number: str):
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.from_number = from_number

    def send(self, to: str, body: str) -> dict:
        try:
            from twilio.rest import Client

            client = Client(self.account_sid, self.auth_token)
            message = client.messages.create(
                body=body, from_=self.from_number, to=to
            )
            return {"ok": True, "sid": message.sid}
        except Exception as exc:  # noqa: BLE001 - surfaced to the agent as text
            return {"ok": False, "error": str(exc)}


class NullSmsSender:
    """Fallback when Twilio is not configured: SMS is politely unavailable."""

    def send(self, to: str, body: str) -> dict:
        return {
            "ok": False,
            "error": "SMS belum dikonfigurasi (kredensial Twilio belum diisi)",
        }


class FakeSmsSender:
    """Test double: records messages instead of sending them."""

    def __init__(self):
        self.sent: list[dict] = []

    def send(self, to: str, body: str) -> dict:
        self.sent.append({"to": to, "body": body})
        return {"ok": True, "sid": "SMxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"}


def build_sms_sender(config: Config | None = None):
    """Twilio sender when credentials exist, else the null sender."""
    from .config import config as default_config

    cfg = config or default_config
    if cfg.has_twilio:
        return TwilioSmsSender(
            cfg.twilio_account_sid, cfg.twilio_auth_token, cfg.twilio_phone_number
        )
    return NullSmsSender()

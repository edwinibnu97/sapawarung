"""Configuration for SapaWarung.

Everything secret comes from environment variables — nothing is stored in
the repo. See .env.example for the variable names. All values are read
lazily so the app can start (and be tested) without any credentials.
"""

import os


def _get(name: str, default: str = "") -> str:
    return os.getenv(name, default or "")


class Config:
    """All settings, read from the environment on access."""

    @property
    def google_api_key(self) -> str:
        return _get("GOOGLE_API_KEY")

    @property
    def gemini_model(self) -> str:
        return _get("GEMINI_MODEL", "gemini-2.5-flash")

    @property
    def twilio_account_sid(self) -> str:
        return _get("TWILIO_ACCOUNT_SID")

    @property
    def twilio_auth_token(self) -> str:
        return _get("TWILIO_AUTH_TOKEN")

    @property
    def twilio_phone_number(self) -> str:
        return _get("TWILIO_PHONE_NUMBER")

    @property
    def public_base_url(self) -> str:
        """Public host (no scheme), e.g. ``abc123.ngrok-free.app``.

        Optional: when empty, /twiml builds the WebSocket URL from the
        request's own Host header (correct when behind ngrok).
        """
        return _get("PUBLIC_BASE_URL")

    @property
    def tts_provider(self) -> str:
        return _get("TTS_PROVIDER", "Google")

    @property
    def tts_language(self) -> str:
        return _get("TTS_LANGUAGE", "id-ID")

    @property
    def tts_voice(self) -> str:
        return _get("TTS_VOICE", "id-ID-Standard-A")

    @property
    def warung_name(self) -> str:
        return _get("WARUNG_NAME", "Warung Sapa")

    @property
    def database_path(self) -> str:
        return _get("DATABASE_PATH", "data/orders.db")

    @property
    def port(self) -> int:
        try:
            return int(_get("PORT", "8080"))
        except ValueError:
            return 8080

    @property
    def has_google_key(self) -> bool:
        return bool(self.google_api_key)

    @property
    def has_twilio(self) -> bool:
        return bool(
            self.twilio_account_sid
            and self.twilio_auth_token
            and self.twilio_phone_number
        )

    def ws_url(self, request_host: str | None = None) -> str:
        host = self.public_base_url or request_host or "localhost"
        return f"wss://{host}/ws"


config = Config()

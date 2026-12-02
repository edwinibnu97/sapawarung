"""Tests for the Gemini turn loop (function calling) with a scripted chat.

No credentials, no network — the Gemini client is replaced by fakes.
"""

from app import agent as agent_mod
from app.sms import FakeSmsSender
from app.store import OrderStore
from app.tools import WarungTools


class FakeResponse:
    def __init__(self, text=None, function_calls=None):
        self.text = text
        self.function_calls = function_calls


class FakeCall:
    def __init__(self, name, args):
        self.name = name
        self.args = args


class ScriptedChat:
    """Returns canned responses in order; records everything sent to it."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.sent = []

    def send_message(self, message):
        self.sent.append(message)
        return self.responses.pop(0)


def _tools(tmp_path):
    store = OrderStore(str(tmp_path / "orders.db"))
    return WarungTools(store, FakeSmsSender())


def test_run_turn_plain_text_reply(tmp_path):
    tools = _tools(tmp_path)
    chat = ScriptedChat([FakeResponse(text="Halo Kak, ada yang bisa dibantu?")])
    assert (
        agent_mod.run_turn(chat, tools, "halo")
        == "Halo Kak, ada yang bisa dibantu?"
    )
    assert chat.sent == ["halo"]


def test_run_turn_executes_tool_and_returns_final_text(tmp_path):
    tools = _tools(tmp_path)
    chat = ScriptedChat(
        [
            FakeResponse(function_calls=[FakeCall("lihat_menu", {})]),
            FakeResponse(text="Ini menu Warung Sapa, Kak."),
        ]
    )
    reply = agent_mod.run_turn(chat, tools, "ada menu apa?")
    assert reply == "Ini menu Warung Sapa, Kak."
    # Second message sent to the model carries the tool result.
    parts = chat.sent[1]
    assert len(parts) == 1
    fn_response = parts[0].function_response
    assert fn_response.name == "lihat_menu"
    assert "Nasi Goreng Spesial" in str(fn_response.response)


def test_run_turn_tool_can_create_order(tmp_path):
    tools = _tools(tmp_path)
    chat = ScriptedChat(
        [
            FakeResponse(
                function_calls=[
                    FakeCall(
                        "buat_pesanan",
                        {
                            "nama_pelanggan": "Budi",
                            "nomor_telepon": "+6281234567890",
                            "alamat": "Jl. Merdeka 10",
                            "pesanan": [
                                {"nama_menu": "Mie Ayam", "jumlah": 2},
                            ],
                        },
                    )
                ]
            ),
            FakeResponse(text="Pesanan sudah dibuat, Kak."),
        ]
    )
    reply = agent_mod.run_turn(chat, tools, "pesan dua mie ayam")
    assert reply == "Pesanan sudah dibuat, Kak."
    order = tools.store.get_order("SW-0001")
    assert order is not None and order["total_idr"] == 26000


def test_run_turn_empty_text_falls_back(tmp_path):
    tools = _tools(tmp_path)
    chat = ScriptedChat([FakeResponse(text="")])
    assert agent_mod.run_turn(chat, tools, "halo") == agent_mod.DEGRADED_REPLY


def test_function_declarations_convert_to_sdk_objects():
    decls = agent_mod._function_declarations()
    assert [d.name for d in decls] == [
        "lihat_menu",
        "cek_harga",
        "buat_pesanan",
        "cek_status_pesanan",
        "ubah_pesanan",
        "kirim_sms_konfirmasi",
    ]
    create = decls[2]
    assert "pesanan" in create.parameters.properties
    assert create.parameters.properties["pesanan"].type == "ARRAY"


def test_system_prompt_is_indonesian_and_mentions_tools():
    prompt = agent_mod.SYSTEM_PROMPT
    assert "Bahasa Indonesia" in prompt
    assert "buat_pesanan" in prompt
    assert "Jangan pernah menebak harga" in prompt

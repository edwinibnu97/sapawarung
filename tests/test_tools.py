"""Tests for the WarungTools (the functions Gemini calls).

No credentials, no network — SMS uses the fake sender.
"""

import pytest

from app.sms import FakeSmsSender, NullSmsSender
from app.store import OrderStore
from app.tools import FUNCTION_DECLARATIONS, WarungTools


@pytest.fixture
def tools(tmp_path):
    store = OrderStore(str(tmp_path / "orders.db"))
    return WarungTools(store, FakeSmsSender())


def test_declarations_cover_all_tools():
    names = {d["name"] for d in FUNCTION_DECLARATIONS}
    assert names == {
        "lihat_menu",
        "cek_harga",
        "buat_pesanan",
        "cek_status_pesanan",
        "ubah_pesanan",
        "kirim_sms_konfirmasi",
    }


def test_lihat_menu_and_cek_harga(tools):
    text = tools.call("lihat_menu", {})
    assert "Nasi Goreng Spesial" in text and "delapan belas ribu rupiah" in text
    assert "lima ribu rupiah" in tools.call("cek_harga", {"nama_menu": "es teh"})
    unknown = tools.call("cek_harga", {"nama_menu": "sate kambing"})
    assert "tidak ada" in unknown


def test_buat_pesanan_end_to_end(tools):
    result = tools.call(
        "buat_pesanan",
        {
            "nama_pelanggan": "Budi",
            "nomor_telepon": "+6281234567890",
            "alamat": "Jl. Merdeka No. 10, Blora",
            "pesanan": [
                {"nama_menu": "Nasi Goreng Spesial", "jumlah": 2},
                {"nama_menu": "Es Teh Manis", "jumlah": 1},
            ],
        },
    )
    assert "SW-0001" in result
    assert "empat puluh satu ribu rupiah" in result  # 2x18000 + 5000
    status = tools.call("cek_status_pesanan", {"kode_pesanan": "SW-0001"})
    assert "baru" in status and "Budi" in status
    assert "tidak ditemukan" in tools.call(
        "cek_status_pesanan", {"kode_pesanan": "SW-9999"}
    )


def test_buat_pesanan_rejects_unknown_menu(tools):
    result = tools.call(
        "buat_pesanan",
        {
            "nama_pelanggan": "Budi",
            "nomor_telepon": "+6281234567890",
            "alamat": "Jl. Merdeka",
            "pesanan": [{"nama_menu": "Sate Kambing", "jumlah": 1}],
        },
    )
    assert "belum bisa dibuat" in result


def test_ubah_pesanan(tools):
    tools.call(
        "buat_pesanan",
        {
            "nama_pelanggan": "Ani",
            "nomor_telepon": "+628987654321",
            "alamat": "Jl. Sudirman 5",
            "pesanan": [{"nama_menu": "Es Teh Manis", "jumlah": 1}],
        },
    )
    changed = tools.call(
        "ubah_pesanan",
        {
            "kode_pesanan": "SW-0001",
            "pesanan": [{"nama_menu": "Es Jeruk", "jumlah": 2}],
        },
    )
    assert "berhasil diubah" in changed
    assert "dua belas ribu rupiah" in changed  # 2x6000


def test_kirim_sms_uses_fake_sender_and_marks_order(tools):
    tools.call(
        "buat_pesanan",
        {
            "nama_pelanggan": "Budi",
            "nomor_telepon": "+6281234567890",
            "alamat": "Jl. Merdeka",
            "pesanan": [{"nama_menu": "Kopi Hitam", "jumlah": 1}],
        },
    )
    result = tools.call("kirim_sms_konfirmasi", {"kode_pesanan": "SW-0001"})
    assert "berhasil dikirim" in result
    assert len(tools.sms_sender.sent) == 1
    assert tools.sms_sender.sent[0]["to"] == "+6281234567890"
    assert "SW-0001" in tools.sms_sender.sent[0]["body"]
    order = tools.store.get_order("SW-0001")
    assert order["sms_sent"] is True


def test_kirim_sms_without_sender_is_graceful(tmp_path):
    store = OrderStore(str(tmp_path / "orders.db"))
    tools = WarungTools(store, NullSmsSender())
    tools.call(
        "buat_pesanan",
        {
            "nama_pelanggan": "Budi",
            "nomor_telepon": "+6281234567890",
            "alamat": "Jl. Merdeka",
            "pesanan": [{"nama_menu": "Kopi Hitam", "jumlah": 1}],
        },
    )
    result = tools.call("kirim_sms_konfirmasi", {"kode_pesanan": "SW-0001"})
    assert "belum dikonfigurasi" in result


def test_unknown_tool_name(tools):
    assert "tidak dikenal" in tools.call("terbang", {})

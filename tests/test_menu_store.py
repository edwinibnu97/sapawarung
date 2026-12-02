"""Tests for the menu, Rupiah words, and the SQLite order store.

No credentials, no network.
"""

import pytest

from app import menu
from app.store import OrderStore, normalize_code


def test_rupiah_words():
    assert menu.rupiah_words(0) == "nol rupiah"
    assert menu.rupiah_words(2000) == "dua ribu rupiah"
    assert menu.rupiah_words(5000) == "lima ribu rupiah"
    assert menu.rupiah_words(1500) == "seribu lima ratus rupiah"
    assert menu.rupiah_words(18000) == "delapan belas ribu rupiah"
    assert menu.rupiah_words(21000) == "dua puluh satu ribu rupiah"
    assert menu.rupiah_words(100000) == "seratus ribu rupiah"
    assert menu.rupiah_words(2500) == "dua ribu lima ratus rupiah"
    assert menu.rupiah_words(1000) == "seribu rupiah"
    assert menu.rupiah_words(11000) == "sebelas ribu rupiah"


def test_find_item_exact_alias_and_substring():
    assert menu.find_item("Nasi Goreng Spesial")["id"] == "nasi-goreng-spesial"
    assert menu.find_item("nasgor")["id"] == "nasi-goreng-spesial"
    assert menu.find_item("es teh")["id"] == "es-teh-manis"
    assert menu.find_item("kopi")["id"] == "kopi-hitam"
    assert menu.find_item("  Mie   Ayam ")["id"] == "mie-ayam"
    assert menu.find_item("sate kambing") is None


def test_format_menu_lists_all_items_with_prices():
    text = menu.format_menu_text()
    for item in menu.MENU:
        assert item["name"] in text
        assert f"Rp{item['price_idr']:,}" in text


def test_normalize_code():
    assert normalize_code("sw-1") == "SW-0001"
    assert normalize_code("SW-0001") == "SW-0001"
    assert normalize_code("SW1") == "SW-0001"
    assert normalize_code("  sw-42 ") == "SW-0042"


@pytest.fixture
def store(tmp_path):
    return OrderStore(str(tmp_path / "orders.db"))


def test_create_order_computes_total_from_menu(store):
    order = store.create_order(
        customer_name="Budi",
        phone="+6281234567890",
        address="Jl. Merdeka No. 10, Blora",
        items=[
            {"nama_menu": "Nasi Goreng Spesial", "jumlah": 2},
            {"nama_menu": "Es Teh Manis", "jumlah": 1},
        ],
    )
    assert order["code"] == "SW-0001"
    assert order["total_idr"] == 2 * 18000 + 5000
    assert order["status"] == "baru"
    assert order["items"][0]["name"] == "Nasi Goreng Spesial"
    assert order["items"][0]["subtotal_idr"] == 36000
    fetched = store.get_order("sw-0001")
    assert fetched is not None and fetched["code"] == "SW-0001"


def test_create_order_rejects_unknown_item(store):
    with pytest.raises(ValueError, match="tidak dikenal"):
        store.create_order(
            customer_name="Budi",
            phone="+6281234567890",
            address="Jl. Merdeka",
            items=[{"nama_menu": "Sate Kambing", "jumlah": 1}],
        )


def test_create_order_rejects_empty_items(store):
    with pytest.raises(ValueError, match="kosong"):
        store.create_order(
            customer_name="Budi",
            phone="+6281234567890",
            address="Jl. Merdeka",
            items=[],
        )


def test_update_items_only_while_baru(store):
    order = store.create_order(
        "Budi",
        "+6281234567890",
        "Jl. Merdeka",
        [{"nama_menu": "Mie Ayam", "jumlah": 1}],
    )
    updated = store.update_items(
        order["code"], [{"nama_menu": "Mie Goreng", "jumlah": 2}]
    )
    assert updated["total_idr"] == 2 * 14000
    store.update_status(order["code"], "dikonfirmasi")
    with pytest.raises(ValueError, match="tidak bisa diubah"):
        store.update_items(
            order["code"], [{"nama_menu": "Es Teh Manis", "jumlah": 1}]
        )


def test_status_flow_and_unknown_code(store):
    order = store.create_order(
        "Ani",
        "+628987654321",
        "Jl. Sudirman 5",
        [{"nama_menu": "Kopi Hitam", "jumlah": 1}],
    )
    assert store.get_order("SW-9999") is None
    with pytest.raises(ValueError, match="tidak dikenal"):
        store.update_status(order["code"], "terbang")
    updated = store.update_status(order["code"], "diantar")
    assert updated["status"] == "diantar"
    assert len(store.list_orders()) == 1

"""SQLite order store for SapaWarung.

All money is computed server-side from the menu — the voice model never
supplies a price or a total. Orders are demo data in a local SQLite file;
nothing here costs money.
"""

import json
import os
import re
import sqlite3
from datetime import datetime, timezone

from . import menu

STATUSES = ("baru", "dikonfirmasi", "disiapkan", "diantar", "selesai", "dibatalkan")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE,
    customer_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    address TEXT NOT NULL,
    items_json TEXT NOT NULL,
    total_idr INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'baru',
    note TEXT DEFAULT '',
    sms_sent INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
)
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_code(code: str) -> str:
    """'sw-1', 'SW-0001' and 'SW-1' all mean order SW-0001."""
    text = str(code or "").strip().upper()
    match = re.fullmatch(r"(?:SW-?)?(\d+)", text)
    if not match:
        return text
    return f"SW-{int(match.group(1)):04d}"


class OrderStore:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        parent = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(parent, exist_ok=True)
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    # -- helpers ----------------------------------------------------------

    @staticmethod
    def _resolve_items(items: list[dict]) -> tuple[list[dict], int]:
        """Resolve caller-supplied items against the menu; compute the total."""
        resolved: list[dict] = []
        total = 0
        for entry in items or []:
            name = str(entry.get("nama_menu") or entry.get("name") or "").strip()
            try:
                qty = int(entry.get("jumlah") or entry.get("qty") or 1)
            except (TypeError, ValueError):
                qty = 1
            qty = max(1, min(qty, 20))
            item = menu.find_item(name)
            if item is None:
                suggestions = menu.suggest_items(name)
                hint = (
                    ", mungkin maksudnya: " + ", ".join(i["name"] for i in suggestions)
                    if suggestions
                    else ""
                )
                raise ValueError(f"Menu tidak dikenal: {name}{hint}.")
            subtotal = item["price_idr"] * qty
            total += subtotal
            resolved.append(
                {
                    "id": item["id"],
                    "name": item["name"],
                    "qty": qty,
                    "price_idr": item["price_idr"],
                    "subtotal_idr": subtotal,
                }
            )
        if not resolved:
            raise ValueError("Pesanan kosong: sebutkan minimal satu menu.")
        return resolved, total

    @staticmethod
    def _row_to_order(row: sqlite3.Row) -> dict:
        order = dict(row)
        order["items"] = json.loads(row["items_json"])
        del order["items_json"]
        order["sms_sent"] = bool(row["sms_sent"])
        return order

    # -- public API -------------------------------------------------------

    def create_order(
        self,
        customer_name: str,
        phone: str,
        address: str,
        items: list[dict],
        note: str = "",
    ) -> dict:
        if not str(customer_name or "").strip():
            raise ValueError("Nama pelanggan wajib diisi.")
        if not str(address or "").strip():
            raise ValueError("Alamat antar wajib diisi.")
        if not str(phone or "").strip():
            raise ValueError("Nomor telepon wajib diisi.")
        resolved, total = self._resolve_items(items)
        with self._connect() as conn:
            cursor = conn.execute(
                """INSERT INTO orders
                   (customer_name, phone, address, items_json, total_idr,
                    status, note, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, 'baru', ?, ?, ?)""",
                (
                    str(customer_name).strip(),
                    str(phone).strip(),
                    str(address).strip(),
                    json.dumps(resolved, ensure_ascii=False),
                    total,
                    str(note or "").strip(),
                    _now(),
                    _now(),
                ),
            )
            order_id = cursor.lastrowid
            code = f"SW-{order_id:04d}"
            conn.execute("UPDATE orders SET code = ? WHERE id = ?", (code, order_id))
            row = conn.execute(
                "SELECT * FROM orders WHERE id = ?", (order_id,)
            ).fetchone()
        return self._row_to_order(row)

    def get_order(self, code: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM orders WHERE code = ?", (normalize_code(code),)
            ).fetchone()
        return self._row_to_order(row) if row else None

    def update_status(self, code: str, status: str) -> dict:
        status = str(status or "").strip().lower()
        if status not in STATUSES:
            raise ValueError(
                f"Status tidak dikenal: {status}. "
                f"Status yang bisa dipakai: {', '.join(STATUSES)}."
            )
        with self._connect() as conn:
            cursor = conn.execute(
                "UPDATE orders SET status = ?, updated_at = ? WHERE code = ?",
                (status, _now(), normalize_code(code)),
            )
            if cursor.rowcount == 0:
                raise ValueError(f"Pesanan {normalize_code(code)} tidak ditemukan.")
            row = conn.execute(
                "SELECT * FROM orders WHERE code = ?", (normalize_code(code),)
            ).fetchone()
        return self._row_to_order(row)

    def update_items(self, code: str, items: list[dict]) -> dict:
        """Replace the items of an order that is still 'baru'."""
        order = self.get_order(code)
        if order is None:
            raise ValueError(f"Pesanan {normalize_code(code)} tidak ditemukan.")
        if order["status"] != "baru":
            raise ValueError(
                f"Pesanan {order['code']} sudah {order['status']}, "
                "isinya tidak bisa diubah lagi."
            )
        resolved, total = self._resolve_items(items)
        with self._connect() as conn:
            conn.execute(
                """UPDATE orders SET items_json = ?, total_idr = ?, updated_at = ?
                   WHERE code = ?""",
                (
                    json.dumps(resolved, ensure_ascii=False),
                    total,
                    _now(),
                    order["code"],
                ),
            )
            row = conn.execute(
                "SELECT * FROM orders WHERE code = ?", (order["code"],)
            ).fetchone()
        return self._row_to_order(row)

    def mark_sms_sent(self, code: str, ok: bool) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE orders SET sms_sent = ?, updated_at = ? WHERE code = ?",
                (1 if ok else 0, _now(), normalize_code(code)),
            )

    def list_orders(self, limit: int = 20) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM orders ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row_to_order(row) for row in rows]

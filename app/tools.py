"""Tools the Gemini voice agent can call during a SapaWarung call.

Function declarations are plain dicts (Gemini API schema) so this module
needs no Gemini SDK import — agent.py converts them. Every tool is real:
prices come from the menu, totals from the store, SMS from Twilio.
"""

from . import menu
from .store import OrderStore

# ---------------------------------------------------------------------------
# Gemini function declarations (plain dicts, converted by agent.py)
# ---------------------------------------------------------------------------

ITEM_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "nama_menu": {
            "type": "STRING",
            "description": "Nama menu seperti di daftar menu, contoh: Nasi Goreng Spesial.",
        },
        "jumlah": {
            "type": "INTEGER",
            "description": "Jumlah porsi yang dipesan, minimal 1.",
        },
    },
    "required": ["nama_menu", "jumlah"],
}

FUNCTION_DECLARATIONS = [
    {
        "name": "lihat_menu",
        "description": (
            "Tampilkan seluruh menu Warung Sapa beserta harganya. "
            "Pakai ini setiap kali pelanggan bertanya ada menu apa saja."
        ),
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "cek_harga",
        "description": (
            "Cek harga satu menu berdasarkan namanya. "
            "Jangan pernah menebak harga — selalu pakai tool ini."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "nama_menu": {
                    "type": "STRING",
                    "description": "Nama menu yang ditanyakan pelanggan.",
                }
            },
            "required": ["nama_menu"],
        },
    },
    {
        "name": "buat_pesanan",
        "description": (
            "Buat pesanan baru setelah pelanggan menyebutkan menu, jumlah, "
            "nama, dan alamat antar. Total dihitung server dari harga menu."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "nama_pelanggan": {
                    "type": "STRING",
                    "description": "Nama pelanggan yang memesan.",
                },
                "nomor_telepon": {
                    "type": "STRING",
                    "description": "Nomor telepon pelanggan (E.164, contoh +6281234567890).",
                },
                "alamat": {
                    "type": "STRING",
                    "description": "Alamat lengkap untuk pengantaran.",
                },
                "pesanan": {
                    "type": "ARRAY",
                    "description": "Daftar menu yang dipesan.",
                    "items": ITEM_SCHEMA,
                },
                "catatan": {
                    "type": "STRING",
                    "description": "Catatan tambahan, contoh: tidak pakai bawang.",
                },
            },
            "required": ["nama_pelanggan", "nomor_telepon", "alamat", "pesanan"],
        },
    },
    {
        "name": "cek_status_pesanan",
        "description": "Cek status pesanan berdasarkan kode pesanan (contoh SW-0001).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "kode_pesanan": {
                    "type": "STRING",
                    "description": "Kode pesanan, contoh SW-0001.",
                }
            },
            "required": ["kode_pesanan"],
        },
    },
    {
        "name": "ubah_pesanan",
        "description": (
            "Ubah isi pesanan yang masih berstatus baru (belum dikonfirmasi). "
            "Ganti seluruh daftar menu dengan daftar yang baru."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "kode_pesanan": {
                    "type": "STRING",
                    "description": "Kode pesanan yang mau diubah, contoh SW-0001.",
                },
                "pesanan": {
                    "type": "ARRAY",
                    "description": "Daftar menu pengganti yang lengkap.",
                    "items": ITEM_SCHEMA,
                },
            },
            "required": ["kode_pesanan", "pesanan"],
        },
    },
    {
        "name": "kirim_sms_konfirmasi",
        "description": (
            "Kirim SMS konfirmasi pesanan ke nomor telepon pelanggan. "
            "Pakai setelah pesanan berhasil dibuat."
        ),
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "kode_pesanan": {
                    "type": "STRING",
                    "description": "Kode pesanan yang dikonfirmasi.",
                },
                "nomor_telepon": {
                    "type": "STRING",
                    "description": "Nomor tujuan SMS (E.164). Bila kosong, pakai nomor di pesanan.",
                },
            },
            "required": ["kode_pesanan"],
        },
    },
]


def _format_items_text(items: list[dict]) -> str:
    parts = []
    for item in items:
        parts.append(
            f"{item['qty']} {item['name']} "
            f"({menu.format_price(item['price_idr'])} per porsi)"
        )
    return "; ".join(parts)


class WarungTools:
    """Executable implementations of the function declarations above."""

    def __init__(self, store: OrderStore, sms_sender=None):
        self.store = store
        self.sms_sender = sms_sender

    # -- individual tools -------------------------------------------------

    def lihat_menu(self) -> str:
        return menu.format_menu_text()

    def cek_harga(self, nama_menu: str = "") -> str:
        item = menu.find_item(nama_menu)
        if item is None:
            suggestions = menu.suggest_items(nama_menu)
            hint = (
                " Mungkin maksudnya: " + ", ".join(i["name"] for i in suggestions) + "."
                if suggestions
                else ""
            )
            return (
                f"Maaf, menu {nama_menu} tidak ada di Warung Sapa.{hint} "
                "Tawarkan untuk melihat daftar menu."
            )
        return (
            f"{item['name']} harganya {menu.format_price(item['price_idr'])}."
        )

    def buat_pesanan(
        self,
        nama_pelanggan: str = "",
        nomor_telepon: str = "",
        alamat: str = "",
        pesanan: list | None = None,
        catatan: str = "",
    ) -> str:
        try:
            order = self.store.create_order(
                customer_name=nama_pelanggan,
                phone=nomor_telepon,
                address=alamat,
                items=pesanan or [],
                note=catatan or "",
            )
        except ValueError as exc:
            return f"Pesanan belum bisa dibuat: {exc}"
        return (
            f"Pesanan berhasil dibuat. Kode pesanan {order['code']}. "
            f"Isi: {_format_items_text(order['items'])}. "
            f"Total {menu.format_price(order['total_idr'])}. "
            f"Nama {order['customer_name']}, alamat antar {order['address']}."
        )

    def cek_status_pesanan(self, kode_pesanan: str = "") -> str:
        order = self.store.get_order(kode_pesanan)
        if order is None:
            return (
                f"Pesanan {kode_pesanan} tidak ditemukan. "
                "Minta pelanggan menyebutkan ulang kodenya, contoh SW-0001."
            )
        return (
            f"Pesanan {order['code']} atas nama {order['customer_name']} "
            f"statusnya {order['status']}. "
            f"Isi: {_format_items_text(order['items'])}. "
            f"Total {menu.format_price(order['total_idr'])}."
        )

    def ubah_pesanan(self, kode_pesanan: str = "", pesanan: list | None = None) -> str:
        try:
            order = self.store.update_items(kode_pesanan, pesanan or [])
        except ValueError as exc:
            return f"Pesanan belum bisa diubah: {exc}"
        return (
            f"Pesanan {order['code']} berhasil diubah. "
            f"Isi baru: {_format_items_text(order['items'])}. "
            f"Total baru {menu.format_price(order['total_idr'])}."
        )

    def kirim_sms_konfirmasi(
        self, kode_pesanan: str = "", nomor_telepon: str | None = None
    ) -> str:
        order = self.store.get_order(kode_pesanan)
        if order is None:
            return f"Pesanan {kode_pesanan} tidak ditemukan, SMS tidak dikirim."
        target = (nomor_telepon or "").strip() or order["phone"]
        if self.sms_sender is None:
            return (
                "SMS tidak bisa dikirim: layanan SMS belum dikonfigurasi. "
                "Sampaikan kode pesanan secara lisan kepada pelanggan."
            )
        body = (
            f"Warung Sapa: pesanan {order['code']} sudah kami terima. "
            f"Total {menu.format_price(order['total_idr'])}. "
            "Pesanan sedang disiapkan. Terima kasih, Kak!"
        )
        result = self.sms_sender.send(to=target, body=body)
        if result.get("ok"):
            self.store.mark_sms_sent(order["code"], True)
            return f"SMS konfirmasi berhasil dikirim ke {target}."
        return (
            f"SMS gagal dikirim ({result.get('error', 'alasan tidak diketahui')}). "
            "Sampaikan kode pesanan secara lisan kepada pelanggan."
        )

    # -- dispatch ---------------------------------------------------------

    def call(self, name: str, args: dict | None = None) -> str:
        """Run one tool by name with the model's arguments."""
        args = dict(args or {})
        handler = {
            "lihat_menu": lambda: self.lihat_menu(),
            "cek_harga": lambda: self.cek_harga(args.get("nama_menu", "")),
            "buat_pesanan": lambda: self.buat_pesanan(
                nama_pelanggan=args.get("nama_pelanggan", ""),
                nomor_telepon=args.get("nomor_telepon", ""),
                alamat=args.get("alamat", ""),
                pesanan=args.get("pesanan") or [],
                catatan=args.get("catatan", ""),
            ),
            "cek_status_pesanan": lambda: self.cek_status_pesanan(
                args.get("kode_pesanan", "")
            ),
            "ubah_pesanan": lambda: self.ubah_pesanan(
                kode_pesanan=args.get("kode_pesanan", ""),
                pesanan=args.get("pesanan") or [],
            ),
            "kirim_sms_konfirmasi": lambda: self.kirim_sms_konfirmasi(
                kode_pesanan=args.get("kode_pesanan", ""),
                nomor_telepon=args.get("nomor_telepon"),
            ),
        }.get(name)
        if handler is None:
            return f"Tool tidak dikenal: {name}."
        try:
            return handler()
        except Exception as exc:  # never crash the call on a tool error
            return f"Tool {name} gagal: {exc}"

"""Menu Warung Sapa + helpers to speak Rupiah prices in Indonesian words.

The voice agent must never invent a price: every price comes from MENU,
and totals are always computed server-side from these prices.
"""

MENU = [
    {
        "id": "nasi-goreng-spesial",
        "name": "Nasi Goreng Spesial",
        "aliases": ["nasgor spesial", "nasgor", "nasi goreng"],
        "price_idr": 18000,
        "category": "makanan",
    },
    {
        "id": "nasi-goreng-ayam",
        "name": "Nasi Goreng Ayam",
        "aliases": ["nasgor ayam"],
        "price_idr": 15000,
        "category": "makanan",
    },
    {
        "id": "mie-ayam",
        "name": "Mie Ayam",
        "aliases": ["mi ayam", "mie ayam bakso"],
        "price_idr": 13000,
        "category": "makanan",
    },
    {
        "id": "mie-goreng",
        "name": "Mie Goreng",
        "aliases": ["mi goreng"],
        "price_idr": 14000,
        "category": "makanan",
    },
    {
        "id": "ayam-geprek",
        "name": "Ayam Geprek + Nasi",
        "aliases": ["geprek", "ayam geprek nasi"],
        "price_idr": 15000,
        "category": "makanan",
    },
    {
        "id": "es-teh-manis",
        "name": "Es Teh Manis",
        "aliases": ["es teh", "teh manis"],
        "price_idr": 5000,
        "category": "minuman",
    },
    {
        "id": "es-jeruk",
        "name": "Es Jeruk",
        "aliases": ["es jeruk peras"],
        "price_idr": 6000,
        "category": "minuman",
    },
    {
        "id": "kopi-hitam",
        "name": "Kopi Hitam",
        "aliases": ["kopi"],
        "price_idr": 8000,
        "category": "minuman",
    },
    {
        "id": "pisang-goreng",
        "name": "Pisang Goreng",
        "aliases": ["pisgor"],
        "price_idr": 10000,
        "category": "makanan",
    },
    {
        "id": "kerupuk",
        "name": "Kerupuk",
        "aliases": ["krupuk"],
        "price_idr": 2000,
        "category": "tambahan",
    },
]

# ---------------------------------------------------------------------------
# Indonesian number words (for spoken prices)
# ---------------------------------------------------------------------------

_ONES = [
    "nol",
    "satu",
    "dua",
    "tiga",
    "empat",
    "lima",
    "enam",
    "tujuh",
    "delapan",
    "sembilan",
    "sepuluh",
    "sebelas",
]


def _under_1000(n: int) -> str:
    if n < 12:
        return _ONES[n]
    if n < 20:
        return _ONES[n - 10] + " belas"
    if n < 100:
        tens, rest = divmod(n, 10)
        words = _ONES[tens] + " puluh"
        return words if rest == 0 else words + " " + _under_1000(rest)
    hundreds, rest = divmod(n, 100)
    words = "seratus" if hundreds == 1 else _ONES[hundreds] + " ratus"
    return words if rest == 0 else words + " " + _under_1000(rest)


def number_words(n: int) -> str:
    """Indonesian words for 0..999.999.999, e.g. 18000 -> 'delapan belas ribu'."""
    if n < 0:
        return "minus " + number_words(-n)
    if n < 1000:
        return _under_1000(n)
    if n < 1_000_000:
        thousands, rest = divmod(n, 1000)
        words = "seribu" if thousands == 1 else _under_1000(thousands) + " ribu"
        return words if rest == 0 else words + " " + _under_1000(rest)
    millions, rest = divmod(n, 1_000_000)
    words = number_words(millions) + " juta"
    if rest == 0:
        return words
    if rest < 1000:
        return words + " " + _under_1000(rest)
    thousands, remainder = divmod(rest, 1000)
    words += " " + ("seribu" if thousands == 1 else _under_1000(thousands) + " ribu")
    return words if remainder == 0 else words + " " + _under_1000(remainder)


def rupiah_words(amount_idr: int) -> str:
    """e.g. 18000 -> 'delapan belas ribu rupiah'."""
    return number_words(amount_idr) + " rupiah"


def format_price(price_idr: int) -> str:
    """Voice-friendly price: words plus digits for the model to compute with."""
    return f"Rp{price_idr:,} ({rupiah_words(price_idr)})"


# ---------------------------------------------------------------------------
# Menu lookup
# ---------------------------------------------------------------------------


def _normalize(text: str) -> str:
    return " ".join(str(text or "").strip().lower().split())


def find_item(query: str) -> dict | None:
    """Find a menu item by name, alias or id. Substring matches allowed."""
    q = _normalize(query)
    if not q:
        return None
    for item in MENU:
        if q in (_normalize(item["id"]), _normalize(item["name"])):
            return item
        if q in [_normalize(a) for a in item["aliases"]]:
            return item
    for item in MENU:
        hay = _normalize(item["name"]) + " " + " ".join(
            _normalize(a) for a in item["aliases"]
        )
        if q in hay or _normalize(item["name"]) in q:
            return item
    return None


def suggest_items(query: str, limit: int = 3) -> list[dict]:
    """Best-effort suggestions when an exact match fails."""
    q = _normalize(query)
    scored = []
    for item in MENU:
        name = _normalize(item["name"])
        score = 0
        for word in q.split():
            if word in name:
                score += 1
        if score:
            scored.append((score, item))
    scored.sort(key=lambda pair: -pair[0])
    return [item for _, item in scored[:limit]]


def format_menu_text() -> str:
    """Menu as voice-friendly text (words + digits) for the model."""
    lines = ["Menu Warung Sapa:"]
    for category in ("makanan", "minuman", "tambahan"):
        items = [i for i in MENU if i["category"] == category]
        if not items:
            continue
        lines.append(category.capitalize() + ":")
        for item in items:
            lines.append(f"- {item['name']}: {format_price(item['price_idr'])}")
    return "\n".join(lines)

"""Formattazione it-IT degli importi, sempre in centesimi interi."""

from decimal import ROUND_HALF_UP, Decimal


def format_cents(cents: int | None, symbol: bool = True) -> str:
    """4116 -> '41,16 €'; 107800 -> '1.078,00 €'."""
    if cents is None:
        return ""
    negative = cents < 0
    cents = abs(int(cents))
    euros, rest = divmod(cents, 100)
    grouped = f"{euros:,}".replace(",", ".")
    text = f"{'-' if negative else ''}{grouped},{rest:02d}"
    return f"{text} €" if symbol else text


def parse_euro(value: str) -> int:
    """'1.078,00' / '1078,00' / '1078.00' / '1078' -> 107800 (centesimi)."""
    text = str(value).strip().replace("€", "").replace(" ", "")
    if not text:
        raise ValueError("Importo mancante")
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    amount = Decimal(text)
    if amount < 0:
        raise ValueError("Importo negativo")
    cents = (amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    if cents != amount * 100:
        raise ValueError("Massimo due decimali")
    return int(cents)


def format_basis_points(bp: int) -> str:
    """200 -> '2,00 %'."""
    whole, rest = divmod(int(bp), 100)
    return f"{whole},{rest:02d} %"

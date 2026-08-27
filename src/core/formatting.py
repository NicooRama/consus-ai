"""Formateo compartido para textos que ve el usuario."""
from __future__ import annotations


def format_number(value: float) -> str:
    """Formato argentino: punto para miles, coma para decimales.

    Los decimales en cero se recortan: 18400.0 -> "18.400".
    """
    formatted = f"{value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    if formatted.endswith(",00"):
        formatted = formatted[:-3]
    return formatted


def format_amount(amount: float, symbol: str = "$") -> str:
    """`format_number` con símbolo de moneda pegado: 18400.0 -> "$18.400"."""
    return f"{symbol}{format_number(amount)}"


_SHOP_LABELS: dict[str, str] = {
    "coto": "Coto",
    "carrefour": "Carrefour",
    "jumbo": "Jumbo",
    "dia": "Día",
    "disco": "Disco",
    "vea": "Vea",
    "changomas": "ChangoMas",
    "makro": "Makro",
}

_WEEK_DAYS: dict[str, str] = {
    "monday": "lunes",
    "tuesday": "martes",
    "wednesday": "miércoles",
    "thursday": "jueves",
    "friday": "viernes",
    "saturday": "sábados",
    "sunday": "domingos",
}


def shop_label(shop_id: str | None) -> str:
    if not shop_id:
        return ""
    return _SHOP_LABELS.get(shop_id.lower(), shop_id.replace("-", " ").title())


def week_days_label(days: list[str]) -> str:
    """"monday", "tuesday" -> "lunes y martes". Lista vacía -> "todos los días"."""
    names = [_WEEK_DAYS.get(d.lower(), d) for d in days]
    if not names:
        return "todos los días"
    if len(names) == 1:
        return f"los {names[0]}"
    return "los " + ", ".join(names[:-1]) + f" y {names[-1]}"

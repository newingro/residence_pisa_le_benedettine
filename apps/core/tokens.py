"""Segnaposto nei testi editoriali: un dato si aggiorna in un punto solo."""

from django.utils.html import escape
from django.utils.safestring import SafeString, mark_safe

TOKENS = {
    "[orario-arrivo]": lambda info: info.checkin_hours,
    "[pec]": lambda info: info.pec,
    "[email]": lambda info: info.operational_email,
    "[telefono-reception]": lambda info: info.reception_phone,
    "[indirizzo]": lambda info: info.full_address,
    "[pagamento]": lambda info: info.payment_text,
    "[nota-notte]": lambda info: info.night_note,
}


def replace_tokens(text, info, html=True):
    if not text or info is None:
        return text
    was_safe = isinstance(text, SafeString)
    result = str(text)
    for token, getter in TOKENS.items():
        if token in result:
            value = getter(info) or ""
            result = result.replace(token, escape(value) if html else value)
    return mark_safe(result) if (was_safe or html) else result

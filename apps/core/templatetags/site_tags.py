from django import template
from django.utils.safestring import mark_safe

from apps.core.formatting import format_basis_points, format_cents
from apps.core.tokens import replace_tokens

register = template.Library()


@register.filter
def euro(cents):
    return format_cents(cents)


@register.filter
def euro_number(cents):
    return format_cents(cents, symbol=False)


@register.filter
def basis_points(bp):
    return format_basis_points(bp)


@register.simple_tag(takes_context=True)
def tokens(context, text):
    """Sostituisce i segnaposto ([orario-arrivo], [pec]…) con i dati pubblicati."""
    return replace_tokens(text, context.get("site_info"))


@register.filter
def obfuscate_none(value):
    return value or ""


@register.simple_tag
def svg_icon(name, label=""):
    icons = {
        "clock": '<path d="M12 7v5l3 2"/><circle cx="12" cy="12" r="9"/>',
        "pin": '<path d="M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11z"/><circle cx="12" cy="10" r="2.5"/>',
        "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>',
        "phone": '<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/>',
        "copy": '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h8"/>',
        "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
        "building": '<path d="M4 21V5l8-3 8 3v16M9 21v-5h6v5M8 9h.01M12 9h.01M16 9h.01M8 13h.01M12 13h.01M16 13h.01"/>',
        "bath": '<path d="M4 12h16v3a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM6 12V5a2 2 0 0 1 4 0"/>',
        "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
        "kitchen": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M4 10h16M8 6.5h.01M12 6.5h.01"/>',
        "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
        "close": '<path d="M6 6l12 12M18 6 6 18"/>',
        "chevron-left": '<path d="m15 6-6 6 6 6"/>',
        "chevron-right": '<path d="m9 6 6 6-6 6"/>',
        "external": '<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
        "doc": '<path d="M7 3h7l5 5v13H7zM14 3v5h5"/>',
    }
    body = icons.get(name, "")
    aria = f' role="img" aria-label="{label}"' if label else ' aria-hidden="true" focusable="false"'
    return mark_safe(
        f'<svg class="icon icon-{name}" viewBox="0 0 24 24" width="24" height="24" fill="none" '
        f'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"{aria}>{body}</svg>'
    )


@register.simple_tag
def render_input(field):
    """Campo con aria-describedby (suggerimento ed errore), aria-invalid e required espliciti."""
    describedby = []
    if field.help_text:
        describedby.append(f"{field.auto_id}-aiuto")
    if field.errors:
        describedby.append(f"{field.auto_id}-errore")
    attrs = {}
    if describedby:
        attrs["aria-describedby"] = " ".join(describedby)
    if field.errors:
        attrs["aria-invalid"] = "true"
    if field.field.required:
        attrs["required"] = True
        attrs["aria-required"] = "true"
    return field.as_widget(attrs=attrs)

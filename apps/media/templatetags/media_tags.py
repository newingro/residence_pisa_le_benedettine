"""Tag per immagini responsive che rispettano lo stato di autorizzazione."""

from django import template
from django.utils.html import format_html, format_html_join

from apps.media.access import image_visible

register = template.Library()

SIZES = {
    "hero": ("fill-{w}x{h}-c60", [(640, 480), (960, 640), (1440, 900), (1920, 1080)]),
    "card": ("fill-{w}x{h}-c50", [(480, 360), (800, 600), (1200, 900)]),
    "wide": ("width-{w}", [(640, 0), (1024, 0), (1600, 0)]),
    "gallery": ("fill-{w}x{h}-c50", [(400, 300), (800, 600)]),
    "full": ("max-{w}x{h}", [(1024, 768), (1800, 1350)]),
    "logo": ("height-{h}", [(0, 48), (0, 96)]),
}


def _specs(kind, fmt):
    pattern, sizes = SIZES[kind]
    return [pattern.format(w=w, h=h) + f"|format-{fmt}" for w, h in sizes]


@register.simple_tag(takes_context=True)
def picture(context, image, kind="card", sizes="100vw", css_class="", alt=None, loading="lazy"):
    """<picture> con varianti WebP e JPEG. Restituisce stringa vuota se l'immagine non è visibile."""
    request = context.get("request")
    if not image_visible(request, image):
        return ""
    webp = image.get_renditions(*_specs(kind, "webp"))
    jpeg = image.get_renditions(*_specs(kind, "jpeg"))
    webp_list = list(webp.values())
    jpeg_list = list(jpeg.values())
    srcset_webp = format_html_join(", ", "{} {}w", ((r.url, r.width) for r in webp_list))
    srcset_jpeg = format_html_join(", ", "{} {}w", ((r.url, r.width) for r in jpeg_list))
    fallback = jpeg_list[-1] if kind != "logo" else jpeg_list[0]
    alt_text = image.description if alt is None else alt
    return format_html(
        '<picture class="{cls}"><source type="image/webp" srcset="{sw}" sizes="{sizes}">'
        '<img src="{src}" srcset="{sj}" sizes="{sizes}" width="{w}" height="{h}" alt="{alt}" '
        'loading="{loading}" decoding="async"></picture>',
        cls=css_class,
        sw=srcset_webp,
        sj=srcset_jpeg,
        sizes=sizes,
        src=fallback.url,
        w=fallback.width,
        h=fallback.height,
        alt=alt_text,
        loading=loading,
    )


@register.simple_tag(takes_context=True)
def image_url(context, image, spec="fill-1200x630|format-jpeg"):
    request = context.get("request")
    if not image_visible(request, image):
        return ""
    return image.get_rendition(spec).url


@register.filter
def visible_for(image, request):
    return image_visible(request, image)

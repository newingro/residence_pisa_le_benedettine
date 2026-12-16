"""Rendering delle campagne: HTML per email (tabelle, stili in linea) e versione testuale."""

import html
import re
from dataclasses import dataclass

from django.conf import settings
from django.template.loader import render_to_string
from django.utils.html import strip_tags

UNSUBSCRIBE_PLACEHOLDER = "%%DISISCRIZIONE%%"


@dataclass
class Rendered:
    subject: str
    html: str
    text: str


def absolute(url: str) -> str:
    return url if url.startswith("http") else settings.SITE_BASE_URL + url


def unapproved_images(campaign) -> list:
    problems = []
    for block in campaign.body:
        if block.block_type == "image":
            image = block.value["image"]
            if image is None or not image.is_public:
                problems.append(image)
    return problems


def _rich_text_to_text(value) -> str:
    source = str(value)
    source = re.sub(r"<li[^>]*>", "\n• ", source)
    source = re.sub(r"<(br|/p|/h\d|/ul|/ol)[^>]*>", "\n", source)
    source = re.sub(r'<a [^>]*href="([^"]+)"[^>]*>(.*?)</a>', r"\2 (\1)", source)
    text = html.unescape(strip_tags(source))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def render_campaign(campaign, unsubscribe_url: str = UNSUBSCRIBE_PLACEHOLDER, request=None) -> Rendered:
    blocks = []
    text_parts = []
    for block in campaign.body:
        kind = block.block_type
        if kind == "heading":
            blocks.append({"type": "heading", "text": block.value})
            text_parts.append(str(block.value).upper())
        elif kind == "paragraph":
            from wagtail.rich_text import expand_db_html

            rich = expand_db_html(block.value.source)
            rich = re.sub(r'href="/', f'href="{settings.SITE_BASE_URL}/', rich)
            blocks.append({"type": "paragraph", "html": rich})
            text_parts.append(_rich_text_to_text(rich))
        elif kind == "image":
            image = block.value["image"]
            if image is None:
                continue
            rendition = image.get_rendition("width-1120|format-jpeg|jpegquality-80")
            blocks.append(
                {
                    "type": "image",
                    "url": absolute(rendition.url),
                    "alt": image.description,
                    "caption": block.value.get("caption", ""),
                    "width": min(560, rendition.width),
                }
            )
            if block.value.get("caption"):
                text_parts.append(f"[Immagine: {block.value['caption']}]")
        elif kind == "button":
            blocks.append({"type": "button", "label": block.value["label"], "url": block.value["url"]})
            text_parts.append(f"{block.value['label']}: {block.value['url']}")
    context = {
        "campaign": campaign,
        "blocks": blocks,
        "unsubscribe_url": unsubscribe_url,
        "site_base_url": settings.SITE_BASE_URL,
    }
    html_body = render_to_string("newsletter/email/campaign.html", context)
    text_body = render_to_string("newsletter/email/campaign.txt", {**context, "text_parts": text_parts})
    return Rendered(subject=campaign.subject, html=html_body, text=text_body)

from django.http import Http404
from wagtail import hooks

from .access import can_view_private_media


@hooks.register("before_serve_document")
def gate_documents(document, request):
    """I documenti non autorizzati (es. bozza della policy) non sono scaricabili dal pubblico."""
    if not document.is_public and not can_view_private_media(request):
        raise Http404

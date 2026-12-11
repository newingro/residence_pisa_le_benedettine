from django.conf import settings
from django.core.files.storage import FileSystemStorage


class GatedMediaStorage(FileSystemStorage):
    """Archivio dei file caricati fuori dalla radice pubblica.

    Gli URL restano /media/<percorso>, ma non sono serviti dal web server:
    li risolve apps.media.views.serve_media, che verifica stato e permessi.
    """

    def __init__(self, **kwargs):
        kwargs.setdefault("location", settings.MEDIA_ROOT)
        kwargs.setdefault("base_url", settings.MEDIA_URL)
        super().__init__(**kwargs)

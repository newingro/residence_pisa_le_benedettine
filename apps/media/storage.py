import mimetypes
from io import BytesIO
from urllib.parse import quote

from django.conf import settings
from django.core.files.base import File
from django.core.files.storage import FileSystemStorage, Storage
from django.utils.deconstruct import deconstructible


class GatedMediaStorage(FileSystemStorage):
    """Archivio dei file caricati fuori dalla radice pubblica.

    Gli URL restano /media/<percorso>, ma non sono serviti dal web server:
    li risolve apps.media.views.serve_media, che verifica stato e permessi.
    """

    def __init__(self, **kwargs):
        kwargs.setdefault("location", settings.MEDIA_ROOT)
        kwargs.setdefault("base_url", settings.MEDIA_URL)
        super().__init__(**kwargs)


@deconstructible
class VercelBlobStorage(Storage):
    """Archivio su Vercel Blob privato (anteprima su Vercel, senza disco persistente).

    I file non hanno URL pubblici: l'indirizzo restituito è /media/<percorso>, servito
    da apps.media.views.serve_media con gli stessi controlli dell'installazione su server.
    Credenziali: variabile BLOB_READ_WRITE_TOKEN creata collegando lo store al progetto.
    """

    access = "private"

    @staticmethod
    def _blob():
        from vercel.blob import sync as blob

        return blob

    def _open(self, name, mode="rb"):
        from vercel.blob import BlobNotFoundError

        try:
            result = self._blob().get_blob(name, access=self.access)
        except BlobNotFoundError as exc:
            raise FileNotFoundError(name) from exc
        return File(BytesIO(result.body), name=name)

    def _save(self, name, content):
        if hasattr(content, "seek"):
            content.seek(0)
        data = content.read()
        self._blob().put_blob(
            name,
            data,
            access=self.access,
            content_type=mimetypes.guess_type(name)[0] or "application/octet-stream",
            add_random_suffix=False,
            allow_overwrite=True,
        )
        return name

    def delete(self, name):
        if name:
            self._blob().delete_blob(name)

    def exists(self, name):
        from vercel.blob import BlobNotFoundError

        try:
            self._blob().head_blob(name)
        except BlobNotFoundError:
            return False
        return True

    def size(self, name):
        return self._blob().head_blob(name).size

    def get_modified_time(self, name):
        return self._blob().head_blob(name).uploaded_at

    def url(self, name):
        return settings.MEDIA_URL + quote(name)

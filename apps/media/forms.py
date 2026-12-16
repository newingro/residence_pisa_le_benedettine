from wagtail.documents.forms import BaseDocumentForm
from wagtail.images.forms import BaseImageForm

from .models import Subject

MIN_LONG_SIDE = 800


class PhotoForm(BaseImageForm):
    """Convalida formato, dimensioni e testo alternativo prima di accettare un'immagine."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "description" in self.fields:
            self.fields["description"].label = "Testo alternativo"
            self.fields["description"].required = True
            self.fields["description"].help_text = (
                "Descrive l'immagine per chi usa un lettore di schermo (es. «Camera singola con letto, "
                "scrivania e finestra sul cortile»). Obbligatorio."
            )

    def clean(self):
        cleaned = super().clean()
        uploaded = cleaned.get("file")
        subject = cleaned.get("subject")
        if uploaded and hasattr(uploaded, "image") and subject != Subject.BRAND:
            width, height = getattr(uploaded.image, "size", (0, 0))
            if max(width, height) and max(width, height) < MIN_LONG_SIDE:
                self.add_error(
                    "file",
                    f"L'immagine misura {width}×{height} px: per le foto servono almeno "
                    f"{MIN_LONG_SIDE} px sul lato lungo.",
                )
        return cleaned


class AttachmentForm(BaseDocumentForm):
    pass

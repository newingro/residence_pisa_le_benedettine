from django.db import models
from wagtail.documents.models import AbstractDocument
from wagtail.images.models import AbstractImage, AbstractRendition, Image


class PublicationStatus(models.TextChoices):
    PLACEHOLDER = "segnaposto", "Segnaposto di anteprima (nessun diritto da verificare)"
    PENDING = "in_attesa", "In attesa di autorizzazione · solo anteprima privata"
    TO_REPLACE = "da_sostituire", "Da sostituire (vecchio gestore) · solo anteprima privata"
    APPROVED = "autorizzata", "Autorizzata per il sito pubblico"
    REJECTED = "respinta", "Non utilizzabile"


PUBLIC_STATUSES = {PublicationStatus.PLACEHOLDER, PublicationStatus.APPROVED}


class Subject(models.TextChoices):
    RESIDENCE = "residence", "Residence: struttura e spazi comuni"
    ROOM = "camera", "Residence: camera"
    HISTORIC = "storica", "Immagine storica"
    CITY = "citta", "Città di Pisa (non è il residence)"
    BRAND = "marchio", "Marchio o logo"
    OTHER = "altro", "Altro"


class RightsMixin(models.Model):
    publication_status = models.CharField(
        "Stato di pubblicazione",
        max_length=20,
        choices=PublicationStatus.choices,
        default=PublicationStatus.PENDING,
        db_index=True,
        help_text="Solo i file «Autorizzata» (o i segnaposto) sono visibili sul sito pubblico. "
        "Gli altri restano nell'anteprima privata del personale.",
    )
    provenance = models.CharField("Provenienza", max_length=255, blank=True)
    author = models.CharField("Autore", max_length=255, blank=True)
    credit = models.CharField("Credito da mostrare", max_length=255, blank=True)
    license = models.CharField("Licenza o autorizzazione", max_length=255, blank=True)
    rights_notes = models.TextField("Note sui diritti (interne)", blank=True)
    source_reference = models.CharField(
        "Riferimento stabile",
        max_length=120,
        blank=True,
        null=True,
        unique=True,
        help_text="Identificativo dell'asset nel kit fornito (es. asset:residence.webp).",
    )

    class Meta:
        abstract = True

    @property
    def is_public(self) -> bool:
        return self.publication_status in PUBLIC_STATUSES


class Photo(RightsMixin, AbstractImage):
    subject = models.CharField(
        "Soggetto", max_length=20, choices=Subject.choices, default=Subject.RESIDENCE, db_index=True
    )

    # Senza «tag»: non servono qui e il widget di Wagtail non ha un'etichetta accessibile.
    admin_form_fields = tuple(f for f in Image.admin_form_fields if f != "tags") + (
        "subject",
        "publication_status",
        "provenance",
        "author",
        "credit",
        "license",
        "rights_notes",
    )

    class Meta(AbstractImage.Meta):
        verbose_name = "immagine"
        verbose_name_plural = "immagini"

    @property
    def is_city(self) -> bool:
        return self.subject == Subject.CITY


class PhotoRendition(AbstractRendition):
    image = models.ForeignKey(Photo, on_delete=models.CASCADE, related_name="renditions")

    class Meta:
        unique_together = (("image", "filter_spec", "focal_point_key"),)


class Attachment(RightsMixin, AbstractDocument):
    version_label = models.CharField(
        "Versione del documento", max_length=80, blank=True, help_text="Es. «rev3 approvata il …»"
    )

    admin_form_fields = (
        "title",
        "file",
        "collection",
        "version_label",
        "publication_status",
        "provenance",
        "author",
        "license",
        "rights_notes",
    )

    class Meta(AbstractDocument.Meta):
        verbose_name = "documento"
        verbose_name_plural = "documenti"

"""I dieci asset del kit fornito: riferimenti stabili, destinazione e stato iniziale.

Se il file è presente in assets-forniti/ viene importato nella mediateca privata
(stato «in attesa» o «da sostituire»: visibile solo nell'anteprima del personale).
Se manca, viene generato un segnaposto dichiarato come tale, sostituibile in un'unica
operazione dalla Mediateca o rilanciando il comando di importazione.
"""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from django.core.files.images import ImageFile
from django.db import transaction
from PIL import Image as PILImage
from PIL import ImageDraw, ImageFont

from .models import Photo, PublicationStatus, Subject


@dataclass(frozen=True)
class AssetSpec:
    filename: str
    title: str
    alt: str
    subject: str
    destination: str
    status_if_provided: str
    provenance: str
    placeholder_size: tuple[int, int] = (1600, 1200)
    color: tuple[int, int, int] = (205, 196, 176)

    @property
    def reference(self) -> str:
        return f"asset:{self.filename}"


ASSETS = [
    AssetSpec(
        "residence.webp", "Cortile e porticato del residence",
        "Cortile interno del residence con il porticato ad archi", Subject.RESIDENCE,
        "Copertina iniziale della home, sostituibile dal gestore", PublicationStatus.PENDING,
        "Kit fornito dalla cliente (chat). Origine e autorizzazione da verificare.", (1920, 1280), (196, 182, 156),
    ),
    AssetSpec(
        "monastero.webp", "Il monastero in una fotografia d'epoca",
        "Fotografia storica in bianco e nero dell'ex monastero delle Benedettine", Subject.HISTORIC,
        "Pagina della storia; credito e data solo se documentati", PublicationStatus.PENDING,
        "Kit fornito dalla cliente. Autore, data e licenza da documentare.", (1600, 1200), (170, 170, 170),
    ),
    AssetSpec(
        "lungarno.webp", "Veduta del Lungarno",
        "Veduta dell'Arno e dei palazzi del Lungarno", Subject.CITY,
        "Contesto e pagina Come arrivare", PublicationStatus.PENDING,
        "Kit fornito dalla cliente. Origine e autorizzazione da verificare.", (1600, 1067), (166, 186, 205),
    ),
    AssetSpec(
        "imgfooter (1).webp", "Una piazza del centro di Pisa",
        "Una piazza del centro storico di Pisa (foto di contesto, non raffigura il residence)", Subject.CITY,
        "Fascia sul contesto pisano; non identificarla come ingresso del residence", PublicationStatus.PENDING,
        "Kit fornito dalla cliente. Origine e autorizzazione da verificare.", (1600, 1067), (186, 176, 150),
    ),
    AssetSpec(
        "camerasingola.webp", "Camera singola",
        "Camera singola con letto, scrivania e bagno privato", Subject.ROOM,
        "Scheda Singola", PublicationStatus.TO_REPLACE,
        "Foto del precedente gestore: da sostituire con nuovo servizio fotografico.", (1600, 1200), (214, 205, 190),
    ),
    AssetSpec(
        "singolacottura.webp", "Singola con angolo cottura",
        "Camera singola con angolo cottura e bagno privato", Subject.ROOM,
        "Scheda Singola con angolo cottura", PublicationStatus.TO_REPLACE,
        "Foto del precedente gestore: da sostituire con nuovo servizio fotografico.", (1600, 1200), (208, 200, 186),
    ),
    AssetSpec(
        "doppiacottura.webp", "Doppia con angolo cottura",
        "Camera doppia con angolo cottura e bagno privato", Subject.ROOM,
        "Scheda Doppia con angolo cottura", PublicationStatus.TO_REPLACE,
        "Foto del precedente gestore: da sostituire con nuovo servizio fotografico.", (1600, 1200), (202, 194, 180),
    ),
    AssetSpec(
        "doppiasingolo.webp", "Doppia con angolo cottura, uso singolo",
        "Camera doppia con angolo cottura, in uso singolo", Subject.ROOM,
        "Scheda Doppia con angolo cottura, uso singolo", PublicationStatus.TO_REPLACE,
        "Foto del precedente gestore: da sostituire con nuovo servizio fotografico.", (1600, 1200), (198, 190, 176),
    ),
    AssetSpec(
        "LogoUniPi (1).webp", "Marchio Università di Pisa (blu)",
        "Università di Pisa", Subject.BRAND,
        "Marchio blu su fondo chiaro (intestazione)", PublicationStatus.PENDING,
        "Kit fornito dalla cliente. Uso del marchio da autorizzare dall'Ateneo.", (0, 0),
    ),
    AssetSpec(
        "logounipi (1) (1).webp", "Marchio Università di Pisa (bianco)",
        "Università di Pisa", Subject.BRAND,
        "Marchio bianco su fondo scuro (footer)", PublicationStatus.PENDING,
        "Kit fornito dalla cliente. Uso del marchio da autorizzare dall'Ateneo.", (0, 0),
    ),
]

BY_FILENAME = {a.filename: a for a in ASSETS}


def _placeholder_bytes(spec: AssetSpec) -> bytes:
    width, height = spec.placeholder_size
    image = PILImage.new("RGB", (width, height), spec.color)
    draw = ImageDraw.Draw(image)
    # Leggero motivo a righe per distinguere il segnaposto da una foto vera.
    for x in range(-height, width, 48):
        draw.line([(x, 0), (x + height, height)], fill=tuple(max(c - 10, 0) for c in spec.color), width=10)
    big = ImageFont.load_default(size=int(height * 0.075))
    small = ImageFont.load_default(size=int(height * 0.04))
    lines = [("SEGNAPOSTO DI ANTEPRIMA", big), (spec.title, small), (f"File atteso: {spec.filename}", small)]
    y = height * 0.36
    for text, font in lines:
        box = draw.textbbox((0, 0), text, font=font)
        w = box[2] - box[0]
        draw.rectangle([(width - w) / 2 - 24, y - 12, (width + w) / 2 + 24, y + (box[3] - box[1]) + 18], fill=(255, 255, 255))
        draw.text(((width - w) / 2, y), text, fill=(11, 60, 120), font=font)
        y += (box[3] - box[1]) + 48
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=82)
    return buffer.getvalue()


@transaction.atomic
def import_or_placeholder(spec: AssetSpec, source_dir: Path | None, *, replace: bool = True):
    """Crea o aggiorna la Photo con riferimento stabile. Restituisce (photo, azione)."""
    photo = Photo.objects.filter(source_reference=spec.reference).first()
    source = (source_dir / spec.filename) if source_dir else None
    if source and source.is_file():
        data = source.read_bytes()
        name = spec.filename.replace(" ", "-").replace("(", "").replace(")", "")
        status = spec.status_if_provided
        provenance = spec.provenance
        action = "importato"
    elif spec.placeholder_size == (0, 0):
        return photo, "assente (nessun segnaposto per i marchi)"
    else:
        if photo is not None:
            return photo, "segnaposto già presente"
        data = _placeholder_bytes(spec)
        name = "segnaposto-" + spec.filename.split(".")[0].replace(" ", "-").replace("(", "").replace(")", "") + ".jpg"
        status = PublicationStatus.PLACEHOLDER
        provenance = "Segnaposto generato per l'anteprima: nessuna foto reale."
        action = "segnaposto creato"
    file = ImageFile(BytesIO(data), name=name)
    if photo is None:
        photo = Photo(title=spec.title, source_reference=spec.reference)
    elif not replace:
        return photo, "esistente"
    else:
        old_name = photo.file.name if photo.file else None
        photo.renditions.all().delete()
        if old_name:
            photo.file.storage.delete(old_name)
        action = "sostituito (" + action + ")"
    photo.file = file
    photo.description = spec.alt
    photo.subject = spec.subject
    photo.publication_status = status
    photo.provenance = provenance
    photo.rights_notes = f"Destinazione prevista: {spec.destination}."
    photo.file_size = len(data)
    photo.file_hash = ""
    photo.focal_point_x = photo.focal_point_y = photo.focal_point_width = photo.focal_point_height = None
    photo.save()
    return photo, action

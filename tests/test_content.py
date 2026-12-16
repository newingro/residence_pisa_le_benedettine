"""Criterio 3 e media: foto, orario e FAQ cambiati in bozza, verificati, pubblicati e ripristinati.
Bozze e media non autorizzati restano privati."""

from io import BytesIO

import pytest
from django.core.files.images import ImageFile
from PIL import Image as PILImage

from apps.core.models import SiteInfo
from apps.media.models import Photo, PublicationStatus
from apps.pages.models import ContentPage, HomePage
from apps.rooms.models import RoomType


def jpeg_bytes(color=(10, 120, 60), size=(1600, 1200)):
    buffer = BytesIO()
    PILImage.new("RGB", size, color).save(buffer, format="JPEG")
    return buffer.getvalue()


def enable_preview(client, user):
    client.force_login(user)
    session = client.session
    session["benedettine_anteprima_bozze"] = True
    session.save()


@pytest.mark.django_db
def test_hours_draft_preview_publish_and_restore(client, manager):
    info = SiteInfo.objects.get()
    original_revision = info.live_revision
    draft = info.get_latest_revision_as_object()
    draft.checkin_from = draft.checkin_from.replace(hour=8)
    revision = draft.save_revision(user=manager)
    # La bozza non è pubblica…
    assert "07:00–23:00" in client.get("/").content.decode()
    # …ma si verifica in anteprima.
    enable_preview(client, manager)
    assert "08:00–23:00" in client.get("/domande-frequenti/").content.decode()
    client.logout()
    revision.publish(user=manager)
    home = client.get("/").content.decode()
    faq = client.get("/domande-frequenti/").content.decode()
    form = client.get("/richiedi-disponibilita/").content.decode()
    assert "08:00–23:00" in home and "08:00–23:00" in faq and "08:00–23:00" in form  # un solo punto di modifica
    original_revision.publish(user=manager)  # ripristino della versione precedente
    assert "07:00–23:00" in client.get("/").content.decode()


@pytest.mark.django_db
def test_faq_change_publish_and_revert(client, manager):
    faq = ContentPage.objects.get(slug="domande-frequenti")
    first_live = faq.live_revision
    draft = faq.get_latest_revision_as_object()
    items = draft.body[0].value["items"]
    items[0]["question"] = "Chi può soggiornare? (nuova formulazione)"
    revision = draft.save_revision(user=manager)
    assert "nuova formulazione" not in client.get("/domande-frequenti/").content.decode()
    revision.publish(user=manager)
    assert "nuova formulazione" in client.get("/domande-frequenti/").content.decode()
    first_live.publish(user=manager)
    assert "nuova formulazione" not in client.get("/domande-frequenti/").content.decode()


@pytest.mark.django_db
def test_room_photo_replaced_everywhere_in_one_operation(client):
    room = RoomType.objects.get(code="singola")
    photo = room.photo
    before = client.get("/camere-e-tariffe/").content.decode()
    old_paths = set(r.file.name for r in photo.renditions.all())
    assert old_paths
    old_name = photo.file.name
    photo.file = ImageFile(BytesIO(jpeg_bytes()), name="nuova-singola.jpg")
    photo.renditions.all().delete()
    photo.file_hash = ""
    photo.save()
    after_rooms = client.get("/camere-e-tariffe/").content.decode()
    after_gallery = client.get("/galleria/").content.decode()
    for path in old_paths:
        assert path not in after_rooms and path not in after_gallery
    assert "nuova-singola" in after_rooms and "nuova-singola" in after_gallery
    assert old_name != photo.file.name and before != after_rooms


@pytest.mark.django_db
def test_pending_media_and_draft_pages_stay_private(client, manager):
    photo = Photo.objects.get(source_reference="asset:residence.webp")
    rendition = photo.get_rendition("fill-480x360|format-jpeg")
    assert client.get(rendition.url).status_code == 200  # segnaposto: pubblico
    Photo.objects.filter(pk=photo.pk).update(publication_status=PublicationStatus.PENDING)
    assert client.get(rendition.url).status_code == 404
    assert client.get(photo.file.url).status_code == 404
    home = client.get("/").content.decode()
    assert rendition.url not in home and "segnaposto-residence" not in home
    # Pagina in bozza: non raggiungibile, nemmeno dal menu.
    assert client.get("/il-residence/").status_code == 404
    assert "/il-residence/" not in client.get("/").content.decode().split('id="menu-principale"')[1].split("</nav>")[0]
    # Documento della policy in attesa: non scaricabile dal pubblico.
    from apps.media.models import Attachment

    doc = Attachment.objects.get(source_reference="doc:policy-cancellazione-rev3")
    assert client.get(doc.url).status_code == 404
    assert client.get(doc.file.url).status_code == 404
    # Il personale verificato li vede nell'anteprima privata.
    enable_preview(client, manager)
    assert client.get(rendition.url).status_code == 200
    assert client.get("/il-residence/").status_code == 200
    assert client.get(doc.url).status_code == 200
    assert client.get(rendition.url)["Cache-Control"] == "private, no-store"


@pytest.mark.django_db
def test_public_site_security_headers_and_no_third_parties(client):
    response = client.get("/")
    csp = response["Content-Security-Policy"]
    assert "default-src 'self'" in csp and "script-src 'self'" in csp
    assert response["Cache-Control"] == "no-cache"
    html = response.content.decode()
    assert "googleapis" not in html and "<iframe" not in html
    assert "SUBM70N" not in html  # SDI interno, non pubblicato
    assert "Siglobal srl" in html and "02333090484" in html and "lebenedettine@legalmail.it" in html


@pytest.mark.django_db
def test_admin_screens_render_for_manager(client, manager):
    client.force_login(manager)
    info = SiteInfo.objects.get()
    room = RoomType.objects.first()
    home = HomePage.objects.get()
    urls = [
        "/gestionale/", "/gestionale/tariffe/", "/gestionale/tariffe/1/", "/gestionale/tariffe/1/pubblica/",
        "/gestionale/richieste/", f"/gestionale/camere/edit/{room.pk}/", f"/gestionale/impostazioni/recapiti/edit/{info.pk}/",
        f"/gestionale/pages/{home.pk}/edit/", "/gestionale/images/", f"/gestionale/images/{Photo.objects.first().pk}/",
        "/gestionale/documents/", "/gestionale/newsletter/campagne/", "/gestionale/newsletter/iscritti/",
        "/gestionale/2fa/",
    ]
    for url in urls:
        response = client.get(url)
        assert response.status_code == 200, (url, response.status_code)

"""Popola l'anteprima locale: ruoli, camere, recapiti, listino in bozza, pagine e media.

    python manage.py seed_anteprima                     # idempotente: non sovrascrive contenuti esistenti
    python manage.py seed_anteprima --assets assets-forniti

Le pagine con dati da verificare (storia, cancellazione, privacy, accessibilità) restano in bozza.
Il listino di riferimento con il ribasso del 2% resta in bozza finché la decorrenza non è approvata.
"""

import datetime
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import Group, Permission
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from wagtail.contrib.redirects.models import Redirect
from wagtail.models import Collection, GroupCollectionPermission, GroupPagePermission, Page, Site

from apps.accounts.models import GROUP_NAMES, NEWSLETTER_SENDER_GROUP, Role
from apps.core.models import SiteInfo
from apps.media.assets import ASSETS, import_or_placeholder
from apps.media.models import Attachment, PublicationStatus
from apps.newsletter.models import NewsletterSettings
from apps.pages.models import ContentPage, HomePage, NewsletterPage, StayRequestPage
from apps.rates.models import DURATION_ORDER, PriceList, PriceListItem, apply_discount
from apps.rooms.models import RoomType

ROOMS = [
    ("singola", "Singola", 1, False, "Camera per una persona con bagno privato.", "camerasingola.webp"),
    ("singola-angolo-cottura", "Singola con angolo cottura", 1, True,
     "Camera per una persona con bagno privato e angolo cottura.", "singolacottura.webp"),
    ("doppia-angolo-cottura", "Doppia con angolo cottura", 2, True,
     "Camera per due persone con bagno privato e angolo cottura.", "doppiacottura.webp"),
    ("doppia-uso-singolo", "Doppia con angolo cottura, uso singolo", 1, True,
     "La camera doppia con angolo cottura, occupata da una sola persona.", "doppiasingolo.webp"),
]

# Listino di riferimento (residence.unipi.it/prezzi-e-camere), in centesimi: notte, settimana, mese.
BASE_PRICES = {
    "singola": (4200, 22000, 55000),
    "singola-angolo-cottura": (4800, 27500, 66000),
    "doppia-angolo-cottura": (7700, 49500, 110000),
    "doppia-uso-singolo": (7200, 44000, 82500),
}

MANAGER_PERMS = [
    "wagtailadmin.access_admin",
    "rooms.view_roomtype", "rooms.change_roomtype", "rooms.publish_roomtype", "rooms.lock_roomtype", "rooms.unlock_roomtype",
    "core.view_siteinfo", "core.change_siteinfo", "core.publish_siteinfo", "core.lock_siteinfo", "core.unlock_siteinfo",
    "rates.view_pricelist", "rates.add_pricelist", "rates.change_pricelist", "rates.publish_pricelist",
    "stays.view_stayrequest", "stays.change_stayrequest", "stays.export_stayrequest",
    "newsletter.view_campaign", "newsletter.add_campaign", "newsletter.change_campaign", "newsletter.delete_campaign",
    "newsletter.lock_campaign", "newsletter.unlock_campaign",
    "newsletter.view_subscriber", "newsletter.view_suppression", "newsletter.add_suppression",
    "mailqueue.view_outboundemail", "mailqueue.retry_outboundemail", "mailqueue.view_capturedemail",
    "wagtailredirects.add_redirect", "wagtailredirects.change_redirect", "wagtailredirects.delete_redirect",
]
ADMIN_PERMS = [
    "wagtailadmin.access_admin",
    "auth.add_user", "auth.change_user", "auth.delete_user", "auth.view_user",
    "auth.add_group", "auth.change_group", "auth.delete_group", "auth.view_group",
    "accounts.manage_staff", "accounts.reset_2fa", "accounts.change_securitysettings",
    "newsletter.change_newslettersettings", "newsletter.change_subscriber", "newsletter.delete_subscriber",
    "newsletter.change_suppression", "newsletter.delete_suppression",
    "wagtailcore.add_site", "wagtailcore.change_site", "wagtailcore.view_site",
    "wagtailcore.add_collection", "wagtailcore.change_collection",
]
SENDER_PERMS = ["newsletter.send_campaign", "newsletter.view_campaign"]

PAGE_SLUGS = {
    "camere": "camere-e-tariffe", "storia": "il-residence", "galleria": "galleria", "arrivare": "come-arrivare",
    "dipartimenti": "dipartimenti", "richiesta": "richiedi-disponibilita", "contatti": "contatti",
    "faq": "domande-frequenti", "cancellazione": "condizioni-di-cancellazione", "privacy": "privacy",
    "accessibilita": "accessibilita", "newsletter": "newsletter",
}


def perm(code: str) -> Permission:
    app_label, codename = code.split(".")
    return Permission.objects.get(content_type__app_label=app_label, codename=codename)


def rich(html: str) -> str:
    return html


def block(kind, value):
    return {"type": kind, "value": value}


class Command(BaseCommand):
    help = "Popola l'anteprima locale con dati di bozza chiaramente distinti da quelli pubblicati."

    def add_arguments(self, parser):
        parser.add_argument("--assets", default=str(Path(settings.BASE_DIR) / "assets-forniti"))
        parser.add_argument("--hostname", default="localhost")
        parser.add_argument("--port", type=int, default=8000)

    @transaction.atomic
    def handle(self, *args, **options):
        self.stdout.write("Ruoli e permessi…")
        self.groups()
        self.stdout.write("Mediateca…")
        photos = self.media(Path(options["assets"]))
        self.stdout.write("Camere…")
        rooms = self.rooms(photos)
        self.stdout.write("Listino di riferimento (bozza)…")
        self.price_list(rooms)
        self.stdout.write("Pagine…")
        pages = self.pages(photos, options["hostname"], options["port"])
        self.stdout.write("Recapiti, orari e gestore…")
        self.site_info(pages, photos)
        self.newsletter_settings(pages)
        self.redirects(pages)
        self.stdout.write(self.style.SUCCESS("Anteprima pronta. Listino e pagine da verificare restano in bozza."))

    # ------------------------------------------------------------------------------------------

    def groups(self):
        specs = {
            GROUP_NAMES[Role.ADMIN]: ADMIN_PERMS,
            GROUP_NAMES[Role.MANAGER]: MANAGER_PERMS,
            NEWSLETTER_SENDER_GROUP: SENDER_PERMS,
        }
        for name, perms in specs.items():
            group, _ = Group.objects.get_or_create(name=name)
            group.permissions.set([perm(p) for p in perms])
        manager = Group.objects.get(name=GROUP_NAMES[Role.MANAGER])
        root_page = Page.get_first_root_node()
        for codename in ("add_page", "change_page", "publish_page", "lock_page", "unlock_page", "bulk_delete_page"):
            GroupPagePermission.objects.get_or_create(
                group=manager, page=root_page, permission=Permission.objects.get(content_type__app_label="wagtailcore", codename=codename)
            )
        root_collection = Collection.get_first_root_node()
        # Wagtail assegna i permessi della mediateca ai modelli base (immagini e documenti),
        # anche quando si usano modelli personalizzati come media.Photo e media.Attachment.
        for app_label, model in (("wagtailimages", "image"), ("wagtaildocs", "document")):
            for action in ("add", "change", "choose", "delete"):
                GroupCollectionPermission.objects.get_or_create(
                    group=manager, collection=root_collection,
                    permission=Permission.objects.get(content_type__app_label=app_label, codename=f"{action}_{model}"),
                )

    def media(self, assets_dir: Path):
        photos = {}
        for spec in ASSETS:
            photo, action = import_or_placeholder(spec, assets_dir if assets_dir.is_dir() else None, replace=False)
            self.stdout.write(f"  {spec.filename}: {action}")
            if photo:
                photos[spec.filename] = photo
        if not Attachment.objects.filter(source_reference="doc:policy-cancellazione-rev3").exists():
            doc = Attachment(
                title="Policy di cancellazione (rev3) · documento da caricare",
                source_reference="doc:policy-cancellazione-rev3",
                publication_status=PublicationStatus.PENDING,
                version_label="segnaposto: in attesa di «Policy di Cancellazione_rev3.docx»",
                provenance="Citato in chat, non incluso nel materiale di lavoro.",
                rights_notes="Sostituire il file con l'originale e impostare «Autorizzata» dopo l'approvazione.",
            )
            doc.file.save("policy-cancellazione-rev3-segnaposto.pdf", ContentFile(_placeholder_pdf()), save=False)
            doc.save()
        return photos

    def rooms(self, photos):
        rooms = {}
        for order, (code, name, occupancy, kitchenette, description, photo_file) in enumerate(ROOMS, start=1):
            room = RoomType.objects.filter(code=code).first()
            if room is None:
                room = RoomType.objects.create(
                    code=code, name=name, occupancy=occupancy, kitchenette=kitchenette, private_bathroom=True,
                    short_description=description, sort_order=order, photo=photos.get(photo_file), live=False,
                )
                room.save_revision().publish()
            rooms[code] = room
        return rooms

    def price_list(self, rooms):
        if PriceList.objects.exists():
            return
        price_list = PriceList.objects.create(
            name="Listino di riferimento con ribasso di gara 2%",
            status=PriceList.Status.DRAFT,
            valid_from=datetime.date(2027, 1, 1),
            discount_bp=200,
            discount_label="Ribasso di gara concordato (2%)",
            source_note=(
                "Base documentale: https://www.residence.unipi.it/prezzi-e-camere/ (listino di riferimento). "
                "Ribasso di gara 2% comunicato da Lucia, uguale per tutte le categorie ammesse. "
                "DA APPROVARE: decorrenza (la data 01/01/2027 è provvisoria), indicazioni su IVA e imposta di soggiorno."
            ),
        )
        for code, room in rooms.items():
            for duration, cents in zip(DURATION_ORDER, BASE_PRICES[code]):
                PriceListItem.objects.create(
                    price_list=price_list, room_type=room, duration=duration, base_cents=cents,
                    net_cents=apply_discount(cents, price_list.discount_bp),
                )

    # ------------------------------------------------------------------------------------------

    def pages(self, photos, hostname, port):
        root = Page.get_first_root_node()
        home = HomePage.objects.first()
        if home:
            by_slug = {p.slug: p.specific for p in home.get_children()}
            return {key: by_slug[slug] for key, slug in PAGE_SLUGS.items() if slug in by_slug} | {"home": home}
        for page in root.get_children():
            if not isinstance(page.specific, HomePage):
                Site.objects.filter(root_page=page).delete()
                page.delete()
        home = HomePage(title="Home", slug="home", hero_image=photos.get("residence.webp"), live=False)
        root.add_child(instance=home)
        Site.objects.update_or_create(
            is_default_site=True,
            defaults={"hostname": hostname, "port": port, "root_page": home, "site_name": "Residence Le Benedettine"},
        )

        def add(page, *, publish=True, menu=True, notes=""):
            page.show_in_menus = menu
            page.live = False
            page.verification_notes = notes
            home.add_child(instance=page)
            revision = page.save_revision()
            if publish:
                revision.publish()
            return page

        p = {}
        p["camere"] = add(ContentPage(
            title="Camere e tariffe", slug="camere-e-tariffe",
            seo_title="Camere e tariffe · Residence Le Benedettine",
            search_description="Quattro tipologie di camera con bagno privato e prezzi per notte, settimana e mese.",
            intro="Quattro tipologie, tutte con bagno privato. Ogni camera ha tre prezzi: notte, settimana e mese. I prezzi sono per camera.",
            body=[
                block("prices", {"title": "Tariffe a confronto", "intro": ""}),
                block("rooms", {"title": "Le camere", "intro": "Scegli una tipologia: il modulo si apre con la camera già selezionata, modificabile."}),
                block("callout", {"tone": "info", "title": "Pagamento", "text": rich("<p>[pagamento] Il modulo online raccoglie solo la richiesta di disponibilità.</p>")}),
            ],
        ))
        p["storia"] = add(ContentPage(
            title="Il residence e la sua storia", slug="il-residence",
            seo_title="Il residence e la sua storia · Residence Le Benedettine",
            intro="Un complesso nato come monastero alla fine del Trecento, sulla riva sud dell'Arno, oggi foresteria dell'Università di Pisa.",
            body=[
                block("image", {"image": photos["monastero.webp"].pk if "monastero.webp" in photos else None, "caption": "Il monastero in una fotografia d'epoca.", "show_credit": True, "size": "normal"}),
                block("heading", {"text": "Dal monastero al Lungarno", "level": "h2"}),
                block("paragraph", rich(
                    "<p>Chiesa e monastero furono costruiti per le monache benedettine nel 1393, sulla riva meridionale dell'Arno. "
                    "Nel basso Medioevo questa zona era detta <i>tegularia</i> per le fornaci di laterizi e di ceramica, "
                    "testimoniate anche da reperti archeologici rinvenuti all'interno del complesso.</p>"
                    "<p>L'edificio cambiò volto più volte. Dopo il passaggio delle monache all'Ordine di Santo Stefano, nel 1565, "
                    "fu ristrutturato nel Cinquecento e di nuovo nel Seicento. Nei lavori del 1643 andarono quasi del tutto perduti gli "
                    "affreschi quattrocenteschi di Benozzo Gozzoli con le Storie di San Benedetto.</p>"
                    "<p>Il prospetto sul fiume si deve all'architetto Domenico Santini, che nel 1850 ridisegnò il rivestimento della "
                    "facciata in forme neogotiche: tre edicole rosso scuro raccordate da paramenti in terra gialla, decorazioni in cotto "
                    "e finestre di gusto gotico, una scelta insolita per l'architettura pisana del tempo.</p>"
                )),
                block("heading", {"text": "Il cortile", "level": "h2"}),
                block("image", {"image": photos["residence.webp"].pk if "residence.webp" in photos else None, "caption": "Il cortile interno con il porticato.", "show_credit": True, "size": "wide"}),
                block("heading", {"text": "Oggi", "level": "h2"}),
                block("paragraph", rich(
                    "<p>Il residence è la foresteria dell'Università di Pisa: accoglie studenti, docenti e ricercatori dell'Ateneo e "
                    "le richieste istituzionali dei suoi dipartimenti. Dal Lungarno Sidney Sonnino si raggiungono a piedi il centro "
                    "storico e le sedi universitarie.</p>"
                )),
            ],
        ), publish=False, notes=(
            "Testo originale redatto dalla scheda del Comune di Pisa (turismo.pisa.it, Ex Monastero delle Benedettine). "
            "VERIFICARE PRIMA DI PUBBLICARE: date e attribuzioni (1393, 1565, 1643, Benozzo Gozzoli, Domenico Santini 1850); "
            "la fonte indica il complesso come «di proprietà privata»: chiarire con l'Ateneo prima di citare la proprietà; "
            "descrizione del cortile e del porticato; foto storica: autore, data e autorizzazione da documentare."
        ))
        gallery_res = [
            ("residence.webp", "Il cortile interno con il porticato"),
            ("camerasingola.webp", "Camera singola"),
            ("singolacottura.webp", "Singola con angolo cottura"),
            ("doppiacottura.webp", "Doppia con angolo cottura"),
            ("doppiasingolo.webp", "Doppia con angolo cottura, uso singolo"),
            ("monastero.webp", "Il monastero in una fotografia d'epoca"),
        ]
        gallery_city = [
            ("lungarno.webp", "L'Arno e i palazzi del Lungarno"),
            ("imgfooter (1).webp", "Una piazza del centro storico di Pisa"),
        ]
        p["galleria"] = add(ContentPage(
            title="Galleria", slug="galleria",
            intro="Le foto del residence e, separate, quelle della città. Seleziona una foto per ingrandirla.",
            body=[
                block("gallery", {"title": "Il residence", "kind": "residence", "intro": "Struttura e camere.",
                                  "items": [{"image": photos[f].pk, "caption": c} for f, c in gallery_res if f in photos]}),
                block("gallery", {"title": "La città", "kind": "citta", "intro": "Foto di contesto: non raffigurano il residence.",
                                  "items": [{"image": photos[f].pk, "caption": c} for f, c in gallery_city if f in photos]}),
            ],
        ))
        p["arrivare"] = add(ContentPage(
            title="Come arrivare", slug="come-arrivare",
            seo_title="Come arrivare · Residence Le Benedettine",
            intro="Indirizzo, orario di arrivo e indicazioni dalla stazione, dall'aeroporto e in auto. La pagina non carica mappe esterne.",
            body=[
                block("route", {"title": "Indirizzo", "image": photos["lungarno.webp"].pk if "lungarno.webp" in photos else None,
                                "caption": "Il Lungarno (foto di contesto)."}),
                block("hours", {"title": "Orario di arrivo"}),
                block("heading", {"text": "Dalla stazione di Pisa Centrale", "level": "h2"}),
                block("paragraph", rich(
                    "<p>Il residence è sulla riva sud dell'Arno, come la stazione. A piedi si raggiunge il fiume procedendo verso nord "
                    "e si prosegue lungo i Lungarni verso ovest fino al Lungarno Sidney Sonnino. In alternativa, taxi dal piazzale della stazione.</p>"
                )),
                block("heading", {"text": "Dall'aeroporto di Pisa", "level": "h2"}),
                block("paragraph", rich(
                    "<p>Il collegamento su rotaia Pisa Mover porta in pochi minuti dall'aeroporto alla stazione di Pisa Centrale; "
                    "da lì si prosegue come indicato sopra.</p>"
                )),
                block("heading", {"text": "In auto", "level": "h2"}),
                block("paragraph", rich(
                    "<p>Il centro storico di Pisa ha zone a traffico limitato. Prima di arrivare in auto scrivi a [email] per "
                    "indicazioni aggiornate su accesso e sosta.</p>"
                )),
                block("callout", {"tone": "warning", "title": "Indicazioni in verifica",
                                  "text": rich("<p>Ingresso, eventuale ZTL, parcheggi e accesso senza gradini sono in corso di conferma. "
                                               "Per esigenze di accessibilità contatta il residence prima dell'arrivo.</p>")}),
            ],
        ), notes="Confermare ingresso effettivo, ZTL, parcheggi, accesso senza gradini e tempi di percorrenza prima delle indicazioni definitive.")
        p["dipartimenti"] = add(StayRequestPage(
            title="Per i dipartimenti", slug="dipartimenti", kind="dipartimento",
            seo_title="Richieste dei dipartimenti · Residence Le Benedettine",
            intro="Preventivi intestati alle strutture dell'Università di Pisa, per una o più camere destinate agli aventi diritto.",
            form_title="Richiesta di preventivo per il dipartimento",
            body=[
                block("heading", {"text": "Come funziona", "level": "h2"}),
                block("list", {"style": "ol", "items": [
                    "Il referente invia la richiesta con date, numero di ospiti e di camere.",
                    "Il gestore verifica la disponibilità e invia un preventivo intestato alla struttura universitaria.",
                    "La struttura invia il buono d'ordine via PEC a [pec].",
                ]}),
                block("pec", {"title": "PEC per i buoni d'ordine", "text": "È l'unica PEC del residence: usala anche per le comunicazioni formali."}),
                block("callout", {"tone": "info", "title": "Chi può soggiornare",
                                  "text": rich("<p>La richiesta del dipartimento non amplia le categorie ammesse: gli ospiti devono rientrare "
                                               "tra gli aventi diritto. Eventuali ulteriori passaggi amministrativi vengono indicati "
                                               "dall'amministrazione del residence ([email]).</p>")}),
            ],
            privacy_text=rich("<p>I dati servono solo a rispondere alla richiesta e a preparare il preventivo.</p>"),
        ), notes="Far approvare dal gestore eventuali ulteriori passaggi amministrativi (fatturazione elettronica, CIG, split payment).")
        p["richiesta"] = add(StayRequestPage(
            title="Richiedi disponibilità", slug="richiedi-disponibilita", kind="individuale",
            seo_title="Richiedi disponibilità · Residence Le Benedettine",
            intro="Per studenti, docenti e ricercatori dell'Università di Pisa. Indica le date e la camera preferita: ti rispondiamo con un preventivo.",
            form_title="Richiesta di disponibilità",
            body=[
                block("list", {"style": "ol", "items": [
                    "Invii la richiesta e ricevi subito un numero di riferimento.",
                    "Il gestore verifica disponibilità e requisiti e ti invia un preventivo via email.",
                    "[pagamento]",
                ]}),
            ],
            privacy_text=rich("<p>I dati servono solo a rispondere alla richiesta e a preparare il preventivo.</p>"),
        ), menu=False)
        p["contatti"] = add(ContentPage(
            title="Contatti", slug="contatti",
            intro="Reception, amministrazione e recapito per i buoni d'ordine.",
            body=[
                block("contacts", {"title": "", "show_reception": True, "show_admin": True, "show_orders": True}),
                block("route", {"title": "Dove siamo", "image": None, "caption": ""}),
                block("management", {"title": "Chi gestisce il residence", "text": rich(
                    "<p>Il residence è gestito da Siglobal srl. Siglobal ha già curato per dieci anni, in global service, la "
                    "Residenza Universitaria I Praticelli di San Giuliano Terme (Pisa): "
                    "<a href=\"https://siglobal.it/global-service/\">l'esperienza ai Praticelli sul sito di Siglobal</a>.</p>"
                )}),
            ],
        ))
        p["faq"] = add(ContentPage(
            title="Domande frequenti", slug="domande-frequenti",
            body=[
                block("faq", {"title": "", "items": [
                    {"question": "Chi può soggiornare al residence?", "answer": rich(
                        "<p>Studenti, docenti e ricercatori dell'Università di Pisa. Sono accolte anche le richieste istituzionali "
                        "dei dipartimenti per i propri aventi diritto: una richiesta del dipartimento non amplia le categorie ammesse.</p>")},
                    {"question": "A che ora posso arrivare?", "answer": rich(
                        "<p>Apertura e check-in: [orario-arrivo]. [nota-notte] Organizza l'arrivo entro l'orario di apertura.</p>")},
                    {"question": "Come richiede un dipartimento?", "answer": rich(
                        "<p>Il referente compila il modulo «Per i dipartimenti» con date, numero di ospiti e di camere. Riceve un "
                        "preventivo intestato alla struttura e invia il buono d'ordine via PEC a [pec].</p>")},
                    {"question": "Come si paga?", "answer": rich(
                        "<p>[pagamento] Il modulo online raccoglie solo la richiesta: non chiede dati di carte e non addebita importi.</p>")},
                    {"question": "Posso cancellare la prenotazione?", "answer": rich(
                        "<p>Le condizioni di cancellazione saranno pubblicate su questo sito dopo l'approvazione. Per una richiesta "
                        "specifica scrivi a [email].</p>")},
                    {"question": "Quanto costa una camera?", "answer": rich(
                        "<p>Ogni tipologia ha un prezzo per notte, per settimana e per mese, indicato per camera nella pagina Camere e tariffe.</p>")},
                ]}),
            ],
        ))
        policy_doc = Attachment.objects.filter(source_reference="doc:policy-cancellazione-rev3").first()
        p["cancellazione"] = add(ContentPage(
            title="Condizioni di cancellazione", slug="condizioni-di-cancellazione",
            body=[
                block("callout", {"tone": "warning", "title": "Testo in attesa di approvazione", "text": rich(
                    "<p>Il documento «Policy di Cancellazione_rev3.docx» non è incluso nel materiale di lavoro. Caricare l'originale in "
                    "Mediateca › Documenti sostituendo il file segnaposto, riportare qui il testo approvato e pubblicare.</p>")}),
                block("document", {"document": policy_doc.pk if policy_doc else None, "label": "Policy di cancellazione (rev3)", "description": ""}),
            ],
        ), publish=False, menu=False, notes="Non inventare scadenze o penali: attendere il testo approvato (rev3).")
        p["privacy"] = add(ContentPage(
            title="Informativa privacy", slug="privacy",
            body=[
                block("callout", {"tone": "warning", "title": "Bozza da completare e approvare", "text": rich(
                    "<p>Informativa a cura del titolare del trattamento. Il sito raccoglie: richieste di soggiorno (dati necessari al "
                    "preventivo), iscrizioni volontarie alla newsletter con doppia conferma, account nominativi del personale. "
                    "Nessun cookie di profilazione, nessuna statistica di terze parti, nessuna mappa esterna.</p>")}),
            ],
        ), publish=False, menu=False, notes="Testo da redigere con il titolare (Siglobal srl) e il DPO: finalità, basi giuridiche, conservazione, diritti.")
        p["accessibilita"] = add(ContentPage(
            title="Accessibilità", slug="accessibilita",
            body=[
                block("callout", {"tone": "info", "title": "Dichiarazione in preparazione", "text": rich(
                    "<p>Il sito è progettato con obiettivo WCAG 2.2 AA. La dichiarazione di accessibilità va compilata sul modello "
                    "AgID dopo la verifica finale sulla versione pubblicata.</p>")}),
            ],
        ), publish=False, menu=False, notes="Compilare la dichiarazione AgID dopo il collaudo sul dominio definitivo.")
        p["newsletter"] = add(NewsletterPage(title="Newsletter", slug="newsletter"), menu=False)

        home.rooms_page = p["camere"]
        home.request_page = p["richiesta"]
        home.search_description = "Foresteria dell'Università di Pisa sul Lungarno: camere con bagno privato per studenti, docenti e ricercatori."
        home.body = [
            block("link_cards", {"title": "Come richiedere", "cards": [
                {"title": "Richiesta individuale", "text": "Studenti, docenti e ricercatori: indica date e camera, ricevi un preventivo via email.",
                 "page": p["richiesta"].pk, "link_label": "Richiedi disponibilità"},
                {"title": "Per i dipartimenti", "text": "Preventivo intestato alla struttura universitaria e buono d'ordine via PEC.",
                 "page": p["dipartimenti"].pk, "link_label": "Percorso per i dipartimenti"},
                {"title": "Arrivo", "text": "Apertura e check-in [orario-arrivo]. [nota-notte]",
                 "page": p["arrivare"].pk, "link_label": "Come arrivare"},
            ]}),
            block("heading", {"text": "Arrivo e indicazioni", "level": "h2"}),
            block("hours", {"title": "Apertura e check-in"}),
            block("route", {"title": "Indirizzo", "image": photos["lungarno.webp"].pk if "lungarno.webp" in photos else None,
                            "caption": "Il Lungarno (foto di contesto)."}),
            block("heading", {"text": "Per i dipartimenti", "level": "h2"}),
            block("paragraph", rich("<p>I dipartimenti dell'Università di Pisa possono chiedere più camere per i propri aventi diritto: "
                                    "il preventivo è intestato alla struttura e il buono d'ordine si invia via PEC.</p>")),
            block("pec", {"title": "PEC per i buoni d'ordine", "text": ""}),
            block("button", {"label": "Percorso per i dipartimenti", "page": p["dipartimenti"].pk, "url": "", "style": "secondary"}),
            block("heading", {"text": "Un ex monastero sul Lungarno", "level": "h2"}),
            block("paragraph", rich("<p>Il residence occupa un complesso nato alla fine del Trecento sulla riva sud dell'Arno.</p>")),
            block("button", {"label": "La storia del residence", "page": p["storia"].pk, "url": "", "style": "secondary"}),
            block("image", {"image": photos["imgfooter (1).webp"].pk if "imgfooter (1).webp" in photos else None,
                            "caption": "Una piazza del centro storico di Pisa. Foto di contesto: non raffigura il residence.",
                            "show_credit": True, "size": "wide"}),
        ]
        home.save_revision().publish()
        p["home"] = home
        return p

    def site_info(self, pages, photos):
        if SiteInfo.objects.exists():
            return
        info = SiteInfo(
            reception_phone="+39 050 28257",
            cin="IT050026B78D6OB9YV",
            company_sdi="SUBM70N",
            logo_light=photos.get("LogoUniPi (1).webp"),
            logo_dark=photos.get("logounipi (1) (1).webp"),
            footer_links=[
                block("link", {"label": "Contatti", "page": pages["contatti"].pk, "url": ""}),
                block("link", {"label": "Domande frequenti", "page": pages["faq"].pk, "url": ""}),
                block("link", {"label": "Condizioni di cancellazione", "page": pages["cancellazione"].pk, "url": ""}),
                block("link", {"label": "Informativa privacy", "page": pages["privacy"].pk, "url": ""}),
                block("link", {"label": "Accessibilità", "page": pages["accessibilita"].pk, "url": ""}),
                block("link", {"label": "Newsletter", "page": pages["newsletter"].pk, "url": ""}),
            ],
            internal_notes=(
                "Da riconfermare al subentro: telefono reception +39 050 28257 e CIN (fonte residence.unipi.it/it/contatti). "
                "Telefono aziendale da confermare (non usare il cellulare del referente informatico). "
                "Codice SDI SUBM70N da verificare prima dell'uso in fatturazione. Orario di check-out non confermato."
            ),
            live=False,
        )
        info.save()
        info.save_revision().publish()

    def newsletter_settings(self, pages):
        cfg = NewsletterSettings.load()
        if not cfg.test_recipients:
            cfg.test_recipients = "lebenedettine@siglobal.it"
            cfg.privacy_page = pages.get("privacy")
            cfg.save()

    def redirects(self, pages):
        site = Site.objects.get(is_default_site=True)
        mapping = {
            "/prezzi-e-camere": pages["camere"], "/it/camere": pages["camere"], "/it/tariffe": pages["camere"],
            "/it/contatti": pages["contatti"], "/it/richiesta": pages["richiesta"], "/it/dipartimenti": pages["dipartimenti"],
            "/it/come-arrivare": pages["arrivare"], "/it/faq": pages["faq"], "/it/il-residence": pages["storia"],
            "/it": pages["home"],
        }
        for old_path, page in mapping.items():
            Redirect.objects.get_or_create(
                old_path=Redirect.normalise_path(old_path), site=site, defaults={"redirect_page": page, "is_permanent": True}
            )


def _placeholder_pdf() -> bytes:
    """PDF minimale e valido che dichiara l'attesa del documento originale."""
    text = "Policy di cancellazione rev3 - documento originale da caricare"
    stream = f"BT /F1 14 Tf 60 760 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out

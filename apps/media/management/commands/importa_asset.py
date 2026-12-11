"""Importa (o sostituisce ovunque) i dieci asset del kit con i loro riferimenti stabili.

    python manage.py importa_asset assets-forniti/

Ogni file sostituisce il segnaposto o la versione precedente mantenendo la stessa immagine
in Mediateca: pagine, schede camera e gallerie si aggiornano in un'unica operazione.
Gli asset importati entrano come «in attesa di autorizzazione» o «da sostituire» e restano
nell'anteprima privata finché il gestore non li autorizza.
"""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.media.assets import ASSETS, import_or_placeholder


class Command(BaseCommand):
    help = "Importa gli asset forniti nella mediateca privata di anteprima."

    def add_arguments(self, parser):
        parser.add_argument("cartella")

    def handle(self, *args, **options):
        folder = Path(options["cartella"])
        if not folder.is_dir():
            raise CommandError(f"Cartella non trovata: {folder}")
        found = 0
        for spec in ASSETS:
            if (folder / spec.filename).is_file():
                photo, action = import_or_placeholder(spec, folder, replace=True)
                found += 1
                self.stdout.write(f"{spec.filename}: {action} → immagine #{photo.pk} ({photo.get_publication_status_display()})")
                if spec.subject == "marchio":
                    from PIL import Image

                    with Image.open(folder / spec.filename) as im:
                        rgb = im.convert("RGB").resize((64, 64))
                        colors = sorted(rgb.getcolors(64 * 64), reverse=True)
                        dominant = next((c for _n, c in colors if sum(c) < 600), None)
                    if dominant:
                        self.stdout.write(f"  colore dominante del marchio: #{dominant[0]:02x}{dominant[1]:02x}{dominant[2]:02x} (aggiornare --brand in static/css/site.css se diverso)")
            else:
                self.stdout.write(self.style.WARNING(f"{spec.filename}: non presente nella cartella"))
        self.stdout.write(self.style.SUCCESS(f"{found} asset importati. Ricordarsi di registrare autore, credito e licenza in Mediateca."))

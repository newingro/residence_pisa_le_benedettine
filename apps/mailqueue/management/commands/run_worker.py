"""Worker in background per email transazionali e campagne newsletter.

    python manage.py run_worker            # ciclo continuo (systemd / docker)
    python manage.py run_worker --once     # un solo giro (cron, test)

Gestisce: recupero dei messaggi rimasti «in invio» dopo un'interruzione, avvio delle
campagne programmate, invio della coda transazionale e delle campagne, pulizia del limitatore.
SIGTERM/SIGINT: termina il messaggio in corso ed esce senza lasciarne a metà.
"""

import logging
import signal
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from apps.core.ratelimit import purge_old
from apps.mailqueue.services import process_outbox, recover_stale
from apps.newsletter.services import (
    complete_finished_campaigns,
    process_campaigns,
    recover_stale_recipients,
    start_due_campaigns,
)

logger = logging.getLogger("benedettine")


class Command(BaseCommand):
    help = "Invia la coda email (transazionale e newsletter) con ritentativi e ripresa dopo interruzioni."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Esegue un solo ciclo ed esce.")
        parser.add_argument("--interval", type=float, default=5.0, help="Secondi di attesa tra i cicli.")
        parser.add_argument("--batch", type=int, default=50, help="Messaggi per ciclo e per flusso.")
        parser.add_argument("--throttle", type=float, default=0.0, help="Pausa tra due email di campagna (secondi).")
        parser.add_argument(
            "--simula-ritardo-registrazione", type=float, default=0.0, dest="slow_record",
            help="Solo per prove di interruzione: attesa tra consegna SMTP e registrazione dell'esito.",
        )

    def handle(self, *args, **options):
        self._stop = False
        signal.signal(signal.SIGTERM, self._request_stop)
        signal.signal(signal.SIGINT, self._request_stop)
        logger.info("worker email avviato")
        cycles = 0
        while not self._stop:
            close_old_connections()
            try:
                self.cycle(options)
            except Exception:  # noqa: BLE001 - il worker non deve fermarsi per un errore singolo
                logger.exception("errore nel ciclo del worker")
            cycles += 1
            if options["once"]:
                break
            slept = 0.0
            while slept < options["interval"] and not self._stop:
                time.sleep(0.25)
                slept += 0.25
        logger.info("worker email terminato")

    def _request_stop(self, signum, frame):
        logger.info("arresto richiesto (segnale %s): completo il messaggio in corso", signum)
        self._stop = True

    def cycle(self, options):
        recovered = recover_stale() + recover_stale_recipients()
        if recovered:
            logger.warning("%s messaggi interrotti segnati come esito incerto o da ritentare", recovered)
        start_due_campaigns()
        sent = process_outbox(limit=options["batch"])
        processed = 0
        while not self._stop:
            hook = (lambda row: time.sleep(options["slow_record"])) if options["slow_record"] else None
            n = process_campaigns(
                limit=1 if options["throttle"] else options["batch"], throttle=options["throttle"], crash_hook=hook
            )
            processed += n
            if n == 0 or options["once"] and processed >= options["batch"]:
                break
        complete_finished_campaigns()
        purge_old()
        if sent or processed:
            logger.info("ciclo: %s transazionali, %s destinatari di campagna", sent, processed)

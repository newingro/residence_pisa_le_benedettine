"""Invito nominativo da riga di comando (es. il primo amministratore).

    python manage.py invita_personale --email nome@siglobal.it --nome Lucia --cognome Rossi --ruolo amministratore

L'email di invito parte dalla coda (worker attivo). Con --stampa-link il collegamento viene
mostrato una sola volta a terminale, per l'avvio quando la posta non è ancora configurata:
non finisce nei log né nel repository.
"""

from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import Role
from apps.accounts.services import InvitationError, create_invitation, invitation_url


class Command(BaseCommand):
    help = "Crea un invito al gestionale (nessuna registrazione libera)."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--nome", required=True)
        parser.add_argument("--cognome", required=True)
        parser.add_argument("--ruolo", choices=[r.value for r in Role], default=Role.ADMIN.value)
        parser.add_argument("--newsletter", action="store_true", help="Concede il permesso di invio newsletter.")
        parser.add_argument("--stampa-link", action="store_true", help="Mostra il collegamento a terminale.")

    def handle(self, *args, **options):
        try:
            invitation, token = create_invitation(
                email=options["email"], first_name=options["nome"], last_name=options["cognome"],
                role=options["ruolo"], can_send_newsletter=options["newsletter"], created_by=None,
            )
        except InvitationError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Invito creato per {invitation.email} ({invitation.get_role_display()}), valido 3 giorni."))
        if options["stampa_link"]:
            self.stdout.write("Collegamento personale (mostrato una sola volta):")
            self.stdout.write(invitation_url(token))
        else:
            self.stdout.write("Il collegamento è stato accodato via email: avviare il worker (run_worker) se non è attivo.")

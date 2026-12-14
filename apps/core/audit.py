"""Registro delle azioni amministrative rilevanti (usa il registro attività di Wagtail)."""

import logging

from wagtail.log_actions import log

logger = logging.getLogger("benedettine")

ACTIONS = {
    "benedettine.listino.salvato": ("Listino salvato", "Listino salvato"),
    "benedettine.listino.duplicato": ("Listino duplicato", "Listino duplicato"),
    "benedettine.listino.pubblicato": ("Listino pubblicato o programmato", "Listino pubblicato o programmato"),
    "benedettine.listino.chiuso": ("Validità del listino chiusa", "Validità del listino chiusa"),
    "benedettine.listino.ritirato": ("Listino ritirato", "Listino ritirato"),
    "benedettine.richiesta.stato": ("Stato della richiesta cambiato", "Stato della richiesta cambiato"),
    "benedettine.richiesta.nota": ("Nota interna aggiunta", "Nota interna aggiunta"),
    "benedettine.richiesta.esportazione": ("Esportazione richieste", "Esportazione richieste"),
    "benedettine.email.ritentata": ("Invio email ritentato", "Invio email ritentato"),
    "benedettine.newsletter.prova": ("Invio di prova", "Invio di prova della campagna"),
    "benedettine.newsletter.programmata": ("Campagna programmata", "Campagna programmata"),
    "benedettine.newsletter.inviata": ("Campagna avviata", "Invio della campagna avviato"),
    "benedettine.newsletter.annullata": ("Programmazione annullata", "Programmazione annullata"),
    "benedettine.newsletter.soppressione": ("Soppressione modificata", "Soppressione modificata"),
    "benedettine.utenti.invito": ("Invito creato", "Invito creato"),
    "benedettine.utenti.invito_revocato": ("Invito revocato", "Invito revocato"),
    "benedettine.utenti.invito_accettato": ("Invito accettato", "Invito accettato"),
    "benedettine.utenti.primo_amministratore": ("Primo amministratore creato", "Primo amministratore creato con il codice monouso"),
    "benedettine.2fa.attivata": ("2FA attivata", "Verifica in due passaggi attivata"),
    "benedettine.2fa.disattivata": ("2FA disattivata", "Verifica in due passaggi disattivata"),
    "benedettine.2fa.codici_rigenerati": ("Codici di recupero rigenerati", "Codici di recupero rigenerati"),
    "benedettine.2fa.codice_recupero_usato": ("Codice di recupero usato", "Codice di recupero usato"),
    "benedettine.2fa.reimpostata": ("2FA reimpostata dall'amministratore", "2FA reimpostata dall'amministratore"),
    "benedettine.2fa.obbligo": ("Obbligo 2FA modificato", "Obbligo 2FA modificato"),
    "benedettine.accesso.bloccato": ("Accesso temporaneamente bloccato", "Troppi tentativi di accesso"),
}


def audit(instance, action: str, user=None, data: dict | None = None):
    """Scrive nel registro attività senza mai includere segreti nei dati."""
    entry = log(instance=instance, action=action, user=user, data=data or {})
    logger.info("audit %s %s#%s user=%s", action, instance.__class__.__name__, getattr(instance, "pk", ""), getattr(user, "pk", None))
    return entry

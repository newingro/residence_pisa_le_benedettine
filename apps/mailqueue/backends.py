"""Backend per l'anteprima: le email non partono, vengono salvate e si leggono nel gestionale
(Impostazioni › Posta dell'anteprima). Sostituisce il raccoglitore locale (Mailpit) dove non c'è SMTP."""

from django.core.mail.backends.base import BaseEmailBackend


class CaptureBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        from .models import CapturedEmail

        sent = 0
        for message in email_messages:
            html = ""
            for content, mimetype in getattr(message, "alternatives", []) or []:
                if mimetype == "text/html":
                    html = content
            CapturedEmail.objects.create(
                mailer=getattr(self, "alias", "") or "default",
                to=", ".join(message.recipients()),
                from_email=str(message.from_email or ""),
                subject=str(message.subject)[:255],
                body_text=str(message.body),
                body_html=html,
                headers={k: str(v) for k, v in (message.extra_headers or {}).items()},
            )
            sent += 1
        return sent

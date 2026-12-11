"""Filtro di log: non lascia passare password, codici, token e chiavi."""

import logging
import re

_PATTERNS = [
    re.compile(r"(?i)(password|passwd|secret|token|otp|code|codice|key|chiave)(\s*[=:]\s*)([^\s,&;]+)"),
    re.compile(r"(?i)(/invito/|/conferma/|/disiscrizione/)([A-Za-z0-9_\-:.]+)"),
]


class RedactSecretsFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # pragma: no cover - messaggi malformati
            return True
        redacted = message
        for pattern in _PATTERNS:
            redacted = pattern.sub(lambda m: m.group(1) + (m.group(2) if m.lastindex >= 3 else "") + "[riservato]", redacted)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True

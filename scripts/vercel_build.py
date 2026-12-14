"""Passi di build su Vercel: migrazioni e dati iniziali dell'anteprima (idempotenti).

Se il database non è ancora collegato al progetto la build prosegue senza migrazioni:
collegare Neon (Storage › Create Database) e ridistribuire.
"""

import os
import subprocess
import sys


def run(*args):
    print("→ python manage.py", " ".join(args), flush=True)
    subprocess.run([sys.executable, "manage.py", *args], check=True)


def main():
    if not (os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL")):
        print("ATTENZIONE: nessun DATABASE_URL. Collegare un database Neon al progetto e ridistribuire.", flush=True)
        return
    run("migrate", "--noinput")
    host = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL") or os.environ.get("VERCEL_URL") or "localhost"
    run("seed_anteprima", "--hostname", host.split(":")[0], "--port", "443", "--verbosity", "0")
    run("check", "--deploy", "--fail-level", "ERROR")


if __name__ == "__main__":
    main()

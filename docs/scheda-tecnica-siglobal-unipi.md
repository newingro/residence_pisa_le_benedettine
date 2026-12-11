# Scheda tecnica · Residence Le Benedettine

Da compilare a cura di Siglobal srl e Università di Pisa. I campi vuoti (`________`) indicano parametri non ancora assegnati.
Non inserire in questa scheda password, chiavi o codici: vanno solo nel file `.env` del server.

## 1. Dominio e server web

| Voce | Valore | Responsabile |
|---|---|---|
| Dominio pubblico previsto | `residence.unipi.it` | UniPi |
| Proprietario del server | Siglobal srl (server di proprietà del committente) | Siglobal |
| Indirizzo IPv4 pubblico stabile del server web | ________ | Siglobal |
| Indirizzo IPv6 (se presente) | ________ | Siglobal |
| Hostname del server | ________ | Siglobal |
| Sistema operativo e versione | ________ | Siglobal |
| Record DNS da creare | `residence.unipi.it  A  <IPv4>` · `AAAA <IPv6>` (eventuale) | UniPi (zona `unipi.it`) |
| Responsabile della zona DNS | ________ | UniPi |
| Certificato TLS | ☐ automatico (Let's Encrypt tramite Caddy, porta 80 raggiungibile) ☐ fornito dall'Ateneo | ________ |
| Responsabile del rinnovo del certificato | ________ | |
| Porte in ingresso | 80 e 443 TCP | Siglobal |
| Porte in uscita | 443 (certificati), 587 o 465 verso i server SMTP | Siglobal |
| Ambiente di esecuzione | ☐ Docker Compose ☐ systemd + Python 3.13 | Siglobal |
| PostgreSQL | versione 16, estensione `btree_gist` | Siglobal |

## 2. Posta

| Voce | Valore | Responsabile |
|---|---|---|
| Casella dedicata del gestore | `lebenedettine@siglobal.it` | Siglobal |
| Provider della casella dedicata | ________ | Siglobal |
| Hostname MX effettivo del servizio di posta | ________ | |
| Priorità MX | ________ | |
| Indirizzo esposto dall'Ateneo | `info@residence.unipi.it` → recapito su `lebenedettine@siglobal.it` | UniPi |
| Record MX di `residence.unipi.it` (se dominio di posta) | ________ | UniPi |
| Copia contestuale di tutta la posta in arrivo | `lebenedettine@siglobal.it` → anche `benedettine@unipi.it` (regola sul server, inoltro con copia) | Siglobal |
| Protezione dai loop | intestazione `X-Loop: lebenedettine@siglobal.it`, nessun inoltro di ritorno da `benedettine@unipi.it` | Siglobal + UniPi |
| PEC (distinta, anche per i buoni d'ordine) | `lebenedettine@legalmail.it` | Siglobal |
| Server SMTP per la posta del sito (notifiche, ricevute, inviti) | host ________ porta ____ TLS ☐ | Siglobal |
| Mittente della posta del sito | `Residence Le Benedettine <lebenedettine@siglobal.it>` ☐ confermato | Siglobal |
| SPF / DKIM / DMARC del dominio mittente | ________ | Siglobal |
| Flusso dedicato alle newsletter: provider | ________ | Siglobal |
| Mittente newsletter approvato | ________ | Siglobal |
| Dominio mittente newsletter con SPF, DKIM, DMARC | ________ | |
| Webhook esiti del provider | `https://residence.unipi.it/webhooks/email/` (segreto condiviso nel `.env`) | Siglobal |

## 3. Referenti

| Ruolo | Nome | Recapito istituzionale |
|---|---|---|
| Referente tecnico Siglobal | ________ | ________ |
| Referente tecnico UniPi (DNS, posta) | ________ | ________ |
| Amministratori del gestionale da invitare | ________ | ________ |
| Gestori del gestionale da invitare | ________ | ________ |
| Persone con permesso di invio newsletter | ________ | ________ |

## 4. Backup

| Voce | Valore |
|---|---|
| Frequenza | ogni notte (proposta: 02:15) |
| Conservazione sul server | 30 giorni |
| Copia fuori dal server (destinazione) | ________ |
| Prova di ripristino eseguita il | ________ |

## 5. Prove di recapito (collaudo con l'Ateneo)

| # | Prova | Arrivo su `lebenedettine@siglobal.it` | Arrivo su `benedettine@unipi.it` | Duplicati o loop | SPF/DKIM/DMARC | Esito e data |
|---|---|---|---|---|---|---|
| 1 | Email esterna a `info@residence.unipi.it` | ☐ | ☐ | ☐ assenti | ☐ | ________ |
| 2 | Email esterna diretta a `lebenedettine@siglobal.it` | ☐ | ☐ | ☐ assenti | ☐ | ________ |
| 3 | Richiesta dal modulo del sito | ☐ | ☐ | ☐ assenti | ☐ | ________ |
| 4 | Richiesta dal modulo dipartimenti | ☐ | ☐ | ☐ assenti | ☐ | ________ |
| 5 | Risposta del gestore al richiedente | — | — | ☐ assenti | ☐ | ________ |
| 6 | Email alla PEC `lebenedettine@legalmail.it` (resta separata) | ☐ non inoltrata | ☐ non inoltrata | — | — | ________ |
| 7 | Newsletter: prova a indirizzo autorizzato | — | — | — | ☐ | ________ |

## 6. Collaudo

| Voce | Valore |
|---|---|
| Data del collaudo | ________ |
| Sito raggiungibile in HTTPS su `residence.unipi.it` | ☐ |
| Primo amministratore invitato e 2FA attiva | ☐ |
| Data concordata per l'obbligo 2FA del personale | ________ |
| Firma Siglobal | ________ |
| Firma UniPi | ________ |

# Esiti delle verifiche di accessibilità e d'uso

Obiettivo: **WCAG 2.2 livello AA** per sito pubblico e schermate realizzate per il gestionale.
Verifiche eseguite l'11 dicembre 2026 sull'anteprima locale (ambiente E2E con listino pubblicato, segnaposto al posto delle foto).
Strumenti: Playwright con Chromium, axe-core 4.10.3 (regole WCAG 2.0, 2.1 e 2.2 A e AA), calcolo dei rapporti di contrasto della palette, test automatici Django.

## Sintesi

- **60 verifiche su 60 superate** nel browser (`node e2e/run.js`, report in `e2e/output/report.json`).
- **axe-core sul sito pubblico: 0 violazioni** in 19 scansioni (9 pagine a 360 px e a 1280 px, più il modulo in stato di errore); 504 controlli di regola superati.
- **axe-core sul gestionale**: 0 violazioni su bacheca, tariffe (elenco, griglia, confronto e pubblicazione), scheda richiesta, invio newsletter, 2FA, sicurezza degli account, inviti, scheda immagine (dopo aver tolto il campo «tag» di Wagtail, che era privo di etichetta). Le altre schermate sono quelle standard di Wagtail 8.1.
- Contrasto: axe ha lasciato «da verificare a mano» due elementi parzialmente coperti (nome nel logotipo, area note); verificati con i colori effettivi qui sotto.

## Verifiche nel browser

| Esito | Verifica |
|---|---|
| superata | 360px: home senza scroll orizzontale |
| superata | 360px: check-in 07:00–23:00 visibile in home |
| superata | 360px: tre tariffe della singola leggibili in home |
| superata | 360px: pagina camere senza scroll orizzontale |
| superata | 360px: scheda Singola con periodo, prezzo e unità vicini |
| superata | Il pulsante della scheda preseleziona la tipologia |
| superata | 360px: check-in visibile nel modulo |
| superata | Errori: sommario messo a fuoco dopo l'invio |
| superata | Errori: messaggio vicino al campo nome |
| superata | Errori: campo marcato aria-invalid |
| superata | Richiesta registrata con riferimento |
| superata | Conferma distinta dall'accettazione del soggiorno |
| superata | Check-in visibile nella conferma |
| superata | Menu mobile: pulsante visibile e chiuso |
| superata | Menu mobile: aperto con aria-expanded |
| superata | Dipartimenti: PEC corretta in chiaro |
| superata | Dipartimenti: copia della PEC annunciata |
| superata | Dipartimenti: check-in visibile |
| superata | Dipartimento: richiesta multi-camera registrata |
| superata | Mailpit: notifica alla casella operativa |
| superata | Mailpit: una sola ricevuta al richiedente (doppio clic) |
| superata | 320px: nessuno scroll orizzontale su / |
| superata | 320px: nessuno scroll orizzontale su /camere-e-tariffe/ |
| superata | 320px: nessuno scroll orizzontale su /galleria/ |
| superata | 320px: nessuno scroll orizzontale su /come-arrivare/ |
| superata | 320px: nessuno scroll orizzontale su /dipartimenti/ |
| superata | 320px: nessuno scroll orizzontale su /richiedi-disponibilita/ |
| superata | 320px: nessuno scroll orizzontale su /contatti/ |
| superata | 320px: nessuno scroll orizzontale su /domande-frequenti/ |
| superata | 320px: nessuno scroll orizzontale su /newsletter/ |
| superata | Tastiera: primo elemento è il collegamento «Vai al contenuto» |
| superata | Tastiera: focus visibile |
| superata | Tastiera: il salto porta al contenuto |
| superata | Galleria: visualizzatore aperto da tastiera |
| superata | Galleria: focus sul pulsante Chiudi |
| superata | Galleria: freccia destra passa alla foto successiva |
| superata | Galleria: controlli visibili |
| superata | Galleria: Esc chiude il visualizzatore |
| superata | Galleria: il focus torna alla miniatura |
| superata | Galleria: foto della città distinte |
| superata | Desktop: tabella confrontabile con intestazioni |

## Scansioni axe-core del sito pubblico

| Scansione | Violazioni | Regole superate |
|---|---:|---:|
| 360 / | 0 | 29 |
| 360 /camere-e-tariffe/ | 0 | 31 |
| 360 /galleria/ | 0 | 25 |
| 360 /come-arrivare/ | 0 | 25 |
| 360 /dipartimenti/ | 0 | 27 |
| 360 /richiedi-disponibilita/ | 0 | 28 |
| 360 /contatti/ | 0 | 24 |
| 360 /domande-frequenti/ | 0 | 25 |
| 360 /newsletter/ | 0 | 27 |
| 1280 / | 0 | 29 |
| 1280 /camere-e-tariffe/ | 0 | 30 |
| 1280 /galleria/ | 0 | 24 |
| 1280 /come-arrivare/ | 0 | 24 |
| 1280 /dipartimenti/ | 0 | 27 |
| 1280 /richiedi-disponibilita/ | 0 | 28 |
| 1280 /contatti/ | 0 | 22 |
| 1280 /domande-frequenti/ | 0 | 24 |
| 1280 /newsletter/ | 0 | 27 |
| 1280 modulo con errori | 0 | 28 |

## Contrasto dei colori (calcolo WCAG)

| Coppia | Rapporto | Requisito |
|---|---:|---|
| Testo `#1b222b` su avorio `#fbf8f1` | 15,11:1 | 4,5:1 |
| Testo secondario `#4a5361` su avorio | 7,33:1 | 4,5:1 |
| Testo secondario su avorio scuro `#f3eee2` | 6,72:1 | 4,5:1 |
| Collegamenti e titoli `#0b3c78` su bianco | 10,87:1 | 4,5:1 |
| Blu `#0b3c78` su azzurro `#e7edf6` (intestazioni tabella) | 9,24:1 | 4,5:1 |
| Bianco su fascia blu `#0b3c78` (orari, pulsanti) | 10,87:1 | 4,5:1 |
| Testo footer `#dfe6f1` su blu scuro `#072a56` | 11,34:1 | 4,5:1 |
| Errore `#b3261e` su `#fdeceb` | 5,72:1 | 4,5:1 |
| Attenzione `#7a4300` su `#fff3dc` | 7,26:1 | 4,5:1 |
| Etichetta bozza `#8a1c7c` su `#fbe9f8` · bianco su `#8a1c7c` | 7,14:1 · 8,27:1 | 4,5:1 |
| Conferma `#1d6b3b` su `#e7f4ec` | 5,76:1 | 4,5:1 |
| Bordo dei campi `#5a6472` su bianco | 6,00:1 | 3:1 (non testo) |
| Contorno di focus `#0b3c78` su avorio | 10,25:1 | 3:1 (non testo) |

## Cosa è stato progettato per l'accessibilità

- Collegamento «Vai al contenuto», ordine di tabulazione naturale, contorno di focus da 3 px sempre visibile.
- Menu mobile con pulsante «Menu/Chiudi», `aria-expanded`, chiusura con Esc e ritorno del focus; senza JavaScript il menu resta visibile.
- Tabella delle tariffe con intestazioni di riga e colonna; su telefono diventa una scheda per camera con periodo, prezzo e unità sulla stessa riga, mantenendo i ruoli di tabella per i lettori di schermo.
- Moduli: etichette visibili, suggerimenti e errori collegati con `aria-describedby`, `aria-invalid`, sommario degli errori messo a fuoco con collegamenti ai campi, nessun limite di tempo, protezione dal doppio invio.
- Galleria: miniature come pulsanti, visualizzatore `<dialog>` con pulsanti visibili Precedente/Successiva/Chiudi, frecce, Esc, contatore annunciato e ritorno del focus; senza JavaScript le miniature aprono l'immagine.
- Immagini: testo alternativo obbligatorio in Mediateca; foto della città etichettate «non è il residence».
- Copia della PEC con conferma annunciata (`role="status"`), indirizzo sempre visibile e selezionabile.
- Riflusso: nessuno scorrimento orizzontale a 320 px (equivalente a ingrandimento 400 % su 1280 px); testo in `rem`; rispetto di `prefers-reduced-motion`.
- Bersagli di tocco di almeno 44×44 px per pulsanti e voci di menu.

## Limiti della verifica

- Non è stata possibile una prova con lettori di schermo reali (NVDA, VoiceOver) né con utenti: va eseguita sul dominio definitivo prima di compilare la dichiarazione di accessibilità AgID (pagina «Accessibilità», in bozza).
- Le foto sono segnaposto: testi alternativi, ritagli e leggibilità vanno ricontrollati quando arriveranno le foto definitive.
- Le schermate standard di Wagtail (editor delle pagine, Mediateca, utenti) seguono l'accessibilità del progetto Wagtail e non sono state scansionate una per una.

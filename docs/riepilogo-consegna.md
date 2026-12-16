# Riepilogo di consegna · anteprima del 11 dicembre 2026

## Cosa funziona in anteprima

**Sito pubblico** (nessuna credenziale, nessuna risorsa di terze parti, nessun cookie di profilazione)
- Home con titolo «Residence Le Benedettine», sottotitolo «La foresteria dell'Università di Pisa», destinatari, pulsanti «Camere e tariffe» e «Richiedi disponibilità», confronto prezzi subito dopo la presentazione, percorso per i dipartimenti, orario di arrivo e indirizzo.
- Fascia con «Apertura e check-in 07:00–23:00», indirizzo e reception su tutte le pagine; footer con Siglobal srl, sede legale, C.F. e P.IVA, email, PEC, sito aziendale, testo sulla parità di genere con il documento di Copma.
- Camere e tariffe: tabella confrontabile su desktop, schede per camera su telefono con periodo, prezzo e unità sulla stessa riga; ogni scheda apre il modulo con la tipologia già scelta e modificabile.
- Galleria con foto del residence separate da quelle della città, visualizzatore accessibile da tastiera.
- Come arrivare con pulsanti di percorso (nessuna mappa caricata nella pagina), indicazioni da stazione, aeroporto e in auto, avviso sulle verifiche in corso.
- Per i dipartimenti: passaggi, PEC `lebenedettine@legalmail.it` in chiaro e copiabile, modulo multi-camera con controlli su ospiti e camere.
- Contatti con reception, amministrazione e buoni d'ordine distinti e la sezione «Chi gestisce il residence» con l'esperienza ai Praticelli.
- FAQ su chi può soggiornare, arrivo, dipartimenti, pagamenti e cancellazioni (senza scadenze o penali inventate, nessun contenuto sulla colazione).
- Newsletter con iscrizione volontaria, conferma via link personale, disiscrizione senza account (anche «one-click» dai client di posta).
- Vecchie URL utili reindirizzate (es. `/prezzi-e-camere/` → `/camere-e-tariffe/`).

**Gestionale** `/gestionale/` (menu: Pagine, Camere, Tariffe, Mediateca, Richieste, Newsletter, Impostazioni, Utenti)
- Bacheca operativa: richieste da leggere ed errori email, tariffe in vigore e prossime variazioni, bozze e immagini in attesa, campagne, anteprima del sito con le bozze, stato 2FA.
- Tariffe: griglia unica con base, ribasso e prezzo pubblico; duplicazione, modifica di una tariffa o del ribasso, decorrenza e fine facoltativa (Europe/Rome), confronto prima/dopo, pubblicazione o programmazione, ritiro, storico con autore; salvataggio unico con controllo di versione; periodi sovrapposti rifiutati anche dal database.
- Editor a blocchi Wagtail con anteprima telefono/desktop, bozze, pubblicazione, storico e ripristino, avviso di modifica concorrente; blocchi dinamici per camere, prezzi, recapiti, orari, PEC, percorso e gestore; segnaposto `[orario-arrivo]`, `[pec]` e simili nei testi.
- Recapiti, orari e gestore in un solo punto, con bozza, anteprima, pubblicazione e ripristino.
- Mediateca con testo alternativo obbligatorio, punto focale e anteprima dei ritagli, utilizzo prima della rimozione, sostituzione globale del file, provenienza, autore, credito, licenza e stato di pubblicazione; i file non autorizzati non sono raggiungibili dal pubblico.
- Richieste: riferimento assegnato prima della conferma, protezione dal doppio clic, ricerca, filtri, stati, note interne, preventivo congelato, segnalazione dei soggiorni a cavallo di due listini, stato delle email con ritentativo, esportazione CSV con permesso dedicato.
- Newsletter: campagne con oggetto, preheader, testo, immagini autorizzate e pulsanti; anteprima HTML e testuale; prova a indirizzi autorizzati; programmazione o invio con conferma e conteggio; esiti per destinatario; soppressioni per disiscrizioni, rimbalzi e reclami; invio solo con il permesso «Invio newsletter».
- Utenti: inviti nominativi, ruoli Amministratore e Gestore, permesso separato di invio newsletter, 2FA TOTP con QR e codici di recupero monouso, reimpostazione tracciata, stato «2FA attiva/non attiva su questo account», obbligo attivabile dall'amministratore, registro attività.

**Verifiche eseguite** (dettagli in [verifiche-accessibilita.md](verifiche-accessibilita.md) e [note-tecniche.md](note-tecniche.md))

| Criterio | Esito |
|---|---|
| 1. A 360 px studentessa e referente di dipartimento | Superato: tre tariffe della singola, richiesta inviata con riferimento, richiesta multi-camera, PEC corretta e copiabile, check-in 07:00–23:00 visibile in ogni passaggio |
| 2. Listino | Superato: 12 tariffe uguali alla tabella; 42,00 → 41,16 anche dopo due salvataggi e una nuova pubblicazione; cambio alla data programmata; conflitto di date rifiutato; prezzo identico tra home e pagina camere |
| 3. Foto, orario, FAQ | Superato: bozza non pubblica, verifica in anteprima, pubblicazione, ripristino; sostituzione di una foto ovunque; bozze e media in attesa non raggiungibili dal pubblico |
| 4. Accessibilità | 60/60 verifiche nel browser, 0 violazioni axe-core (WCAG 2.2 A/AA) su sito e schermate del gestionale realizzate; prova con lettori di schermo reali da fare sul dominio definitivo |
| 5. Accessi | Superato: invito, login con limite di tentativi, TOTP, codice di recupero valido una sola volta, obbligo 2FA anche sulle chiamate dirette; un gestore senza permesso non invia campagne |
| 6. Newsletter nel raccoglitore locale | Superato: iscrizione, conferma, prova, invio programmato, esclusione di chi si disiscrive dopo la programmazione; `kill -9` del worker durante l'invio: 40 messaggi a 40 destinatari, nessun doppione |
| 7. Istruzioni | [Guida rapida](guida-rapida-lucia.md) e [note tecniche](note-tecniche.md) |
| Backup | Backup e ripristino provati su una base dati nuova (conteggi e media identici) e nello stack Docker |
| Installazione | Immagine Docker costruita e stack completo avviato: PostgreSQL, web, worker, Caddy con HTTPS |

Test automatici: 44 (`pytest`). Verifiche E2E: `e2e/run.js`, `e2e/worker_interruption.sh`.

## Dati in bozza nell'anteprima

- **Listino di riferimento con ribasso di gara 2%**: bozza, decorrenza provvisoria 01/01/2027. Il sito pubblico mostra «Tariffe in aggiornamento» finché non viene pubblicato.
- Pagine in bozza: Il residence e la sua storia, Condizioni di cancellazione, Informativa privacy, Accessibilità.
- Immagini: i dieci asset del kit non erano nel materiale ricevuto da questa sessione; al loro posto ci sono segnaposto dichiarati («SEGNAPOSTO DI ANTEPRIMA»). Con `manage.py importa_asset assets-forniti/` i file entrano nella mediateca privata come «in attesa» (foto delle camere del vecchio gestore: «da sostituire») e sostituiscono i segnaposto ovunque.

## Verifiche esterne ancora aperte

1. **Listino**: approvazione della decorrenza e delle indicazioni su IVA e imposta di soggiorno (campo «Nota pubblica sotto le tariffe»), poi pubblicazione.
2. **Foto e autorizzazioni**: consegna dei dieci file, autore, credito e licenza di ciascuno; nuove foto delle camere al posto di quelle del precedente gestore; identificazione dello scatto di Wikipedia proposto come copertina; uso autorizzato dei marchi UniPi; colore del marchio da allineare.
3. **Policy di cancellazione rev3**: caricare `Policy di Cancellazione_rev3.docx` e pubblicare il testo approvato.
4. **Telefono societario** di Siglobal (il footer lo mostra solo quando inserito).
5. **Conferma di recapiti e CIN**: telefono della reception +39 050 28257 e CIN IT050026B78D6OB9YV (dati del sito precedente); codice SDI SUBM70N da verificare prima della fatturazione.
6. **Email dei gestori da invitare** e data dell'obbligo 2FA.
7. **Configurazione della posta**: SMTP del sito, mittente e provider della newsletter, regola di copia di tutta la posta della casella dedicata verso `benedettine@unipi.it` con protezione dai loop, webhook degli esiti.
8. **IP del server, MX e test con UniPi**: scheda [scheda-tecnica-siglobal-unipi.md](scheda-tecnica-siglobal-unipi.md).

Contenuti che lo stesso incarico chiede di confermare prima della pubblicazione:
- dettagli storici della pagina «Il residence e la sua storia» (date, attribuzioni; la fonte del Comune descrive il complesso come «di proprietà privata»: da chiarire prima di citare la proprietà);
- ingresso, eventuale ZTL, parcheggi e accesso senza gradini nella pagina «Come arrivare»;
- testi dell'informativa privacy e della dichiarazione di accessibilità (pagine in bozza).

I cinque messaggi vocali non sono stati trascritti e il DOCX della policy non era disponibile: se arrivano, confrontarli con le decisioni scritte più recenti (11 dicembre) prima della pubblicazione.

# Residence Le Benedettine: analisi del sito attuale e brainstorming per il nuovo sistema

> **Nota (11 dicembre 2026) · documento di lavoro superato per le condizioni di gestione.** Questa analisi descrive il vecchio sito e la gestione precedente (Società Cooperativa Ballarò): recapiti, PEC, orari, pagamenti, cancellazioni e foto qui citati **non** valgono per la nuova gestione di Siglobal srl. Fanno fede l'incarico di sviluppo e i documenti in `docs/` (riepilogo di consegna, guida, note tecniche). Restano utili i dati di base del listino di riferimento e l'inventario delle URL.

> Analisi del sito **www.residence.pi.it** fatta l'11 dicembre 2026 su una copia completa: 121 pagine HTML in 5 lingue, 267 immagini, CSS e JS, intestazioni del server, sitemap e robots, più gli screenshot desktop (1280 px) e mobile (390 px).
> Tutti i dati qui sotto vengono dal sito live, salvo dove è scritto "da verificare".

---

## 0. In sintesi

1. **Non è un sito di appartamenti turistici.** È la **foresteria dell'Università di Pisa**: 44 camere con bagno privato in un ex monastero del 1393 sul Lungarno Sidney Sonnino 18. Può soggiornare solo chi viene per attività dell'Ateneo (niente turisti), con un'autocertificazione ai sensi del DPR 445/2000. La proprietà è dell'**Università di Pisa**. La gestione è in concessione, dal 2014, alla **Società Cooperativa Ballarò** (Palermo, P.IVA 05450820823).
2. **Il gestionale (PMS) è TeamSystem Hospitality.** Il sito ne usa il booking engine solo per chi ha un **codice di prenotazione** dato da un Dipartimento. Tutti gli altri passano da un **modulo di richiesta → preventivo per email → pagamento online della prima notte**.
3. **Tecnicamente il sito è già moderno e fatto bene.** È stato rifatto tra ottobre e dicembre 2026: Astro statico, circa 3 KB di JavaScript in tutto, nessun cookie e nessuna terza parte, CSP rigorosa, WCAG 2.2 AA, 5 lingue con hreflang e JSON-LD. **Non serve rifare la grafica da zero.**
4. **Il vero limite è che non si può modificare niente senza uno sviluppatore.** Testi, foto e prezzi sono scritti nell'HTML statico. Il prezzo "42 €" compare **97 volte** in 100 pagine. Per cambiarlo servono uno sviluppatore, una nuova build e una nuova pubblicazione.
5. **Il listino non ha un motore di calcolo.** Ha tre prezzi fissi (notte, settimana, mese) per 4 tipologie. Per un soggiorno di 10, 20 o 45 notti il conto lo fa la reception a mano. Gli **sconti impliciti sono incoerenti**: lo sconto settimanale va dall'8% al 25%, e ci sono "scalini" per cui 2 settimane costano più di un mese (vedi §3).
6. **Il server è a rischio.** Le intestazioni HTTP dichiarano **CentOS, PHP 7.4.13 e OpenSSL 1.1.1g, tutti fuori supporto da anni**. Su questo server passa il modulo che riceve **documenti d'identità**.
7. **La direzione proposta:** tenere il front-end (design, accessibilità, prestazioni) e aggiungere una **piattaforma di gestione** con cinque parti:
   - un editor di contenuti multilingua;
   - le camere;
   - listini, **sconti in %** e promozioni con un **motore prezzi**;
   - un workflow di richieste, preventivi e pagamenti;
   - un portale per i Dipartimenti.

   Il tutto integrato con TeamSystem, non al suo posto.

---

## 1. Contesto di business (come funziona oggi)

| Aspetto | Situazione attuale |
|---|---|
| Struttura | Ex monastero di San Benedetto (1393), facciata del 1850 (arch. Domenico Santini), accanto al Centro Congressi Le Benedettine |
| Camere | 44 su tre piani, tutte con bagno privato; 4 tipologie in vendita (vedi §3); "alcune doppie sono piccoli appartamenti" |
| Spazi comuni | Reception (8–24, di notte personale residente), sala studio al 1° piano, area relax (3 ambienti, distributori, microonde), giardino con chiostro, terrazzo, lavanderia a gettoni |
| Servizi in camera | Wi-Fi eduroam/UniPi, cavo di rete, TV 32" usabile come monitor, aria condizionata, chiave elettronica, biancheria, kit cortesia, pulizia 3 volte a settimana |
| Chi può soggiornare | Studenti (master, dottorato, specializzazione, mobilità, tirocini), docenti anche visiting, ricercatori e assegnisti, partecipanti a convegni ed eventi UniPi. **Niente turisti.** |
| Canale 1: richiesta individuale | Modulo online con dati, autocertificazione, documento d'identità e firma → la reception verifica → **preventivo per email** → l'ospite conferma **pagando online la prima notte** → saldo e imposta di soggiorno in struttura |
| Canale 2: Dipartimenti | Email alla reception → preventivo intestato all'ente → **buono d'ordine via PEC** (ordini.ballaro@legalmail.it) |
| Canale 3: prenota con codice | Il Dipartimento (o la reception) dà un codice → l'ospite prenota e paga sul **booking engine di TeamSystem Hospitality** (`hospitality-guest.teamsystem.cloud/booking-engine/residence-le-benedettine`) |
| Controllo | **Ogni email a info@residence.pi.it va in copia all'Università di Pisa**, che controlla la gestione in concessione |
| Cancellazione | Gratis fino a 14 giorni prima; dopo si paga la prima notte; in caso di no-show, l'intero soggiorno |
| Extra | Colazione a buffet **solo per gruppi**, 8 €/persona; **5 posti auto** in giardino (ingresso da via San Paolo 72, in ZTL, con targa registrata dalla reception) |
| Identificativi | CIN IT050026B78D6OB9YV; pagina Facebook `foresteriainpisa` |

**Cosa comporta per il progetto:** "sconti" e "promozioni" qui hanno un senso diverso da un sito turistico. Non è marketing per riempire camere. Sono soprattutto:

- **sconti per durata** (soggiorni lunghi, mesi);
- **convenzioni con enti e Dipartimenti**;
- **codici** per eventi e convegni;
- eventuali **tariffe per periodo** (anno accademico, estate).

C'è anche un possibile vincolo da verificare: **le tariffe potrebbero essere fissate o approvate dall'Università** nel contratto di concessione. In quel caso servono un flusso di approvazione e lo storico delle modifiche.

---

## 2. Inventario del sito (20 pagine × 5 lingue = 100 URL)

| IT | EN | ES | DE | FR |
|---|---|---|---|---|
| `/it/` | `/en/` | `/es/` | `/de/` | `/fr/` |
| `/it/il-residence/` | `/en/the-residence/` | `/es/la-residencia/` | `/de/das-haus/` | `/fr/la-residence/` |
| `/it/camere/` | `/en/rooms/` | `/es/habitaciones/` | `/de/zimmer/` | `/fr/chambres/` |
| `/it/camere/singola/` | `/en/rooms/single/` | `/es/habitaciones/individual/` | `/de/zimmer/einzelzimmer/` | `/fr/chambres/simple/` |
| `/it/camere/singola-angolo-cottura/` | `/en/rooms/single-kitchenette/` | `/es/habitaciones/individual-cocina/` | `/de/zimmer/einzelzimmer-kochnische/` | `/fr/chambres/simple-kitchenette/` |
| `/it/camere/doppia-angolo-cottura/` | `/en/rooms/double-kitchenette/` | `/es/habitaciones/doble-cocina/` | `/de/zimmer/doppelzimmer-kochnische/` | `/fr/chambres/double-kitchenette/` |
| `/it/camere/doppia-uso-singolo/` | `/en/rooms/double-single-use/` | `/es/habitaciones/doble-uso-individual/` | `/de/zimmer/doppelzimmer-einzelnutzung/` | `/fr/chambres/double-usage-individuel/` |
| `/it/chi-puo-soggiornare/` | `/en/who-can-stay/` | `/es/quien-puede-alojarse/` | `/de/wer-hier-wohnen-kann/` | `/fr/qui-peut-sejourner/` |
| `/it/tariffe/` | `/en/rates/` | `/es/tarifas/` | `/de/preise/` | `/fr/tarifs/` |
| `/it/dipartimenti/` | `/en/departments/` | `/es/departamentos/` | `/de/fachbereiche/` | `/fr/departements/` |
| `/it/richiesta/` (+ `?camera=…`) | `/en/request/` | `/es/solicitud/` | `/de/anfrage/` | `/fr/demande/` |
| `/it/prenota/` | `/en/book/` | `/es/reservar/` | `/de/buchen/` | `/fr/reserver/` |
| `/it/come-arrivare/` | `/en/getting-here/` | `/es/como-llegar/` | `/de/anreise/` | `/fr/acces/` |
| `/it/contatti/` | `/en/contact/` | `/es/contacto/` | `/de/kontakt/` | `/fr/contact/` |
| `/it/guida-al-soggiorno/` | `/en/guest-guide/` | `/es/guia-de-estancia/` | `/de/aufenthalt/` | `/fr/guide-du-sejour/` |
| `/it/faq/` | `/en/faq/` | `/es/preguntas-frecuentes/` | `/de/faq/` | `/fr/faq/` |
| `/it/societa-cooperativa-ballaro/` | `/en/ballaro-cooperative/` | `/es/cooperativa-ballaro/` | `/de/genossenschaft-ballaro/` | `/fr/cooperative-ballaro/` |
| `/it/privacy/` | `/en/privacy/` | `/es/privacidad/` | `/de/datenschutz/` | `/fr/confidentialite/` |
| `/it/accessibilita/` | `/en/accessibility/` | `/es/accesibilidad/` | `/de/barrierefreiheit/` | `/fr/accessibilite/` |
| `/it/uso-delle-immagini/` | `/en/image-use/` | `/es/uso-de-imagenes/` | `/de/bildnutzung/` | `/fr/utilisation-des-images/` |

- `/` è una copia di `/it/`, con canonical verso `/it/` (x-default).
- Navigazione principale: Il Residence · Camere · Chi può soggiornare · Tariffe · Come arrivare · Contatti. CTA fisse: **Richiedi disponibilità** e **Prenota con codice**.
- Le 5 lingue sono **complete e allineate**: stessi prezzi e stesse pagine, con slug tradotti.

**Cosa comporta per il progetto:** il nuovo sistema deve gestire **slug diversi per lingua** e redirect 301 automatici quando uno slug cambia. Deve anche indicare, pagina per pagina, quali traduzioni sono indietro rispetto all'italiano.

---

## 3. Listino attuale e sconti "impliciti"

Prezzi a camera, IVA 10% inclusa. Sono identici in tutte e 5 le lingue.

| Tipologia | Ospiti | 1 notte | 1 settimana | €/notte (sconto) | 1 mese | €/notte (sconto) |
|---|---|---|---|---|---|---|
| Singola | 1 | 42 € | 220 € | 31,43 (**−25,2%**) | 550 € | 18,33 (**−56,3%**) |
| Singola con angolo cottura | 1 | 48 € | 275 € | 39,29 (**−18,2%**) | 660 € | 22,00 (**−54,2%**) |
| Doppia con angolo cottura | 2 | 77 € | 495 € | 70,71 (**−8,2%**) | 1100 € | 36,67 (**−52,4%**) |
| Doppia uso singolo | 1 | 72 € | 440 € | 62,86 (**−12,7%**) | 825 € | 27,50 (**−61,8%**) |

(Per il calcolo: 1 mese = 30 notti.)

**Altre regole di prezzo presenti nei testi:**
- Imposta di soggiorno del Comune di Pisa: **2,50 € a persona per notte**, fino alla **3ª notte da novembre a Pasqua** e fino alla **5ª notte nel resto dell'anno**. La Pasqua cambia data ogni anno, quindi il calcolo va fatto da un algoritmo. Le esenzioni previste dal regolamento comunale sono da verificare.
- Colazione: solo per gruppi, 8 €/persona.
- Pagamento: prima notte online alla conferma; il resto in struttura.

### Problemi del listino attuale (spunti per il brainstorming)

1. **Lo sconto settimanale non segue una logica unica**: −25% sulla singola, −8% sulla doppia.
2. **Ci sono "scalini" di prezzo.** Ecco cosa succede se si combinano i pacchetti nel modo più conveniente per l'ospite:

   | Esempio | Combinando i pacchetti | In proporzione (settimana o mese diviso per notti) |
   |---|---|---|
   | Singola, 20 notti | **550 €** (conviene il mese intero) | 629 € (*più del mese!*) |
   | Doppia uso singolo, 15 notti | **825 €** (2 settimane costano 880 €, più del mese) | 943 € |
   | Doppia AC, 45 notti | 2167 € (48,2 €/notte) | **1650 €** (36,7 €/notte) |
   | Singola, 10 notti | 346 € (1 settimana + 3 notti) | 314 € |

   Tra i due metodi la differenza arriva a **più di 500 €** per lo stesso soggiorno. Oggi la regola effettiva sta nella testa della reception. **Serve una regola esplicita e configurabile.**
3. **"Doppia uso singolo" è la stessa camera fisica della "Doppia con angolo cottura", occupata da una persona.** È una **tariffa per occupazione**, non una tipologia. Se nel nuovo sistema diventasse una tipologia separata, la disponibilità verrebbe contata due volte.
4. **Non c'è stagionalità** e non ci sono tariffe dedicate per eventi o convenzioni, se non tramite i codici di TeamSystem.

---

## 4. Analisi tecnica

### 4.1 Stack rilevato

| Livello | Cosa c'è |
|---|---|
| Front-end | **Astro** (file `/_astro/*`), sito **interamente statico**. Ultima modifica dei file: 4 dic 2026 |
| JavaScript | 3 script in tutto: menu mobile (463 B), modulo di richiesta con firma su canvas (2,6 KB), modulo "prenota con codice" (251 B). Nessun framework lato client |
| CSS | Un solo file, 25 KB, con design token: `--blu #225dd7`, `--notte #1a315d`, scala tipografica fluida, target di tocco da 48 px |
| Font | Inter (titoli) e Titillium Web (testo), **ospitati sul sito**, con preload |
| Immagini | `<picture>` con AVIF, WebP e JPG a 400, 640, 960 e 1280 px, `srcset`/`sizes` e lazy loading. Copyright nei metadati IPTC/XMP |
| Back-end | Un solo endpoint, `/api/richiesta/` (POST multipart), in **PHP 7.4.13** |
| Server | **Apache/2.4.37 (centos), OpenSSL/1.1.1g** |
| Booking | Form GET verso TeamSystem Hospitality con i parametri `lng`, `quantity`, `secret_code`, `start`, `end`, `adults_1` |
| Mappa | Solo un link a OpenStreetMap, nessun embed, quindi nessuna terza parte |

### 4.2 Sicurezza e privacy

- ✅ Le intestazioni sono **eccellenti**: CSP `default-src 'self'` con lo script inline autorizzato tramite hash e `form-action` limitato a TeamSystem; HSTS; `X-Frame-Options: DENY`; COOP; Permissions-Policy; `nosniff`.
- ✅ Nessun cookie, nessuna statistica, nessuna terza parte, quindi **nessun banner cookie**. È un punto di forza da difendere.
- ✅ Il modulo ha un honeypot (`website`), un controllo sul tempo di compilazione (`started`), validazione lato server con l'elenco dei campi errati, e firma disegnata con alternativa digitata (accessibile).
- 🔴 **Il server dichiara componenti fuori supporto**:
  - CentOS 8: aggiornamenti terminati a fine 2021 (Stream 8 a maggio 2024);
  - PHP 7.4: fine supporto a novembre 2022;
  - OpenSSL 1.1.1: fine supporto a settembre 2023.

  Su questo server transitano **documenti d'identità e firme**.
- 🟠 L'intestazione `X-Powered-By: PHP/7.4.13` rivela a chiunque la versione di PHP.
- 🟡 La privacy dichiara che **documento, firma e PDF vengono cancellati subito dopo l'invio per email** e che le richieste si conservano 12 mesi (nella casella email). Se il nuovo sistema salverà le richieste in un database, l'informativa va riscritta.

### 4.3 SEO

- ✅ Title e description curati per ogni pagina e lingua, con il prezzo nel title delle camere ("Camera singola a Pisa da 42 € a notte").
- ✅ Canonical, `hreflang` (5 lingue + x-default), Open Graph con immagine 1200×630, Twitter card.
- ✅ JSON-LD `LodgingBusiness` con amenityFeature, indirizzo, CIN, `priceRange` e `parentOrganization` Università di Pisa.
- ✅ `sitemap.xml` con 100 URL e alternate; `robots.txt` blocca `/api/`.
- 🟡 La sitemap non ha `lastmod`.
- 🟡 Il JSON-LD non ha coordinate `geo`, orari di check-in e check-out, `Offer` o `HotelRoom` per le tipologie, e `FAQPage` per le FAQ.
- 🟡 Il file AVIF viene servito **senza Content-Type** (Apache non conosce il tipo MIME). Si corregge con una riga di configurazione.
- 🟡 Compressione gzip ma non brotli. Gli asset hanno cache `immutable` di un anno (bene), l'HTML è `no-cache` (corretto).

### 4.4 Accessibilità

- ✅ Dichiarazione di accessibilità AgID (Legge 4/2004) del 31/10/2026: obiettivo WCAG 2.2 AA, test con axe-core su tutte le pagine a 390 e 1280 px, skip link con scorciatoie Alt+Shift+C/N, contrasto ≥ 4,5:1, rispetto di `prefers-reduced-motion`.
- ✅ Alt text descrittivi sulle foto principali; immagini decorative con `alt` vuoto quando c'è già un titolo o una didascalia.
- ⚠️ **Qualunque editor introdotto non deve poter rompere l'accessibilità.** Servono alt obbligatorio, gerarchia dei titoli bloccata, colori solo dalla palette e un controllo automatico prima della pubblicazione.

### 4.5 Prestazioni

Misurate da un container cloud, quindi solo indicative. Tempo fino a fine caricamento di rete:

| Pagina | Desktop | Mobile |
|---|---|---|
| Home | 2,2 s | 1,5 s |
| Camere, Tariffe, Richiesta | 0,75–1,1 s | 0,8–1,1 s |

Le pagine sono leggere: 10–35 KB di HTML. Le varianti di immagine pesano in tutto circa 12 MB, ma ogni pagina scarica solo quelle della sua risoluzione.

### 4.6 Design e UX (dagli screenshot)

- Stile istituzionale vicino a Designers Italia/UniPi: barra blu con il logo dell'Ateneo e il selettore lingue, CTA blu, card pulite, tipografia ampia. È coerente e leggibile, e su mobile funziona bene.
- La home racconta bene: hero sul chiostro, numeri chiave (44, 10 min, 1393, H24), spazi, chi può soggiornare, camere con prezzo, i 3 passaggi della richiesta, dove siamo, storia, FAQ, CTA finale.
- La scheda camera ha una galleria e un box prezzi notte/settimana/mese con una CTA che preseleziona la camera nel modulo (`?camera=single`).
- 🟡 **Le foto sono del 28/10/2014**, cioè di 12 anni fa. Alcune sono a bassa risoluzione e visibilmente sgranate (per esempio il bagno nella scheda Singola). Ogni tipologia ha solo 3–5 foto.
- 🟡 Non si vede nessuna disponibilità e **non c'è una stima del prezzo** per le date scelte. L'ospite deve inviare il modulo e aspettare.
- 🟡 Il modulo di richiesta è lungo (una ventina di campi, documento e firma), ma è giustificato dall'autocertificazione. Si può migliorare dividendolo in passaggi, mostrando la stima del prezzo e salvando una bozza.

### 4.7 Contenuti mancanti

Ricerca nel testo italiano dell'intero sito:

| Tema | Occorrenze |
|---|---|
| Accessibilità fisica: ascensore, camere per persone con disabilità, carrozzina | **0** |
| Orario di check-out / rilascio camera | **0** |
| Animali | **0** |
| Fumo | **0** |
| Esenzioni dall'imposta di soggiorno | **0** |
| Recensioni, Google Business Profile, Instagram | **0** (c'è solo Facebook) |

Inoltre il modulo permette di indicare dei **bambini**, ma le camere ospitano al massimo 2 persone e non c'è nessuna informazione su culle o letti aggiunti.

---

## 5. Cosa NON perdere nel nuovo sistema

1. Prestazioni del sito statico: HTML leggero, quasi zero JavaScript, immagini responsive.
2. **Zero terze parti, zero cookie, nessun banner.** Font, mappa e statistiche devono restare "privacy-first".
3. Accessibilità WCAG 2.2 AA e la dichiarazione AgID (da rifare se il sito cambia in modo rilevante).
4. CSP e intestazioni di sicurezza.
5. Le 5 lingue complete, con slug tradotti e hreflang.
6. Il processo di **autocertificazione con documento e firma**, la **copia all'Università** di ogni richiesta e le regole di conservazione dichiarate nella privacy.
7. I testi, che sono chiari, brevi e onesti ("Non accogliamo soggiorni turistici").

---

## 6. Brainstorming: il nuovo sistema

### 6.1 Principio guida

> **"Il sito pubblico resta veloce, accessibile e senza terze parti. Dietro c'è un pannello che permette a Ballarò di cambiare tutto da sola, senza uno sviluppatore."**

### 6.2 I moduli della piattaforma

#### A. Editor dei contenuti, "tipo website builder" ma con guard-rail

- **Modifica visuale sulla pagina reale**: clic su un testo per modificarlo, trascinamento di un'immagine per sostituirla, anteprima live prima di pubblicare.
- **Pagine a blocchi** da una libreria **chiusa** di componenti già accessibili: hero, testo, galleria, griglia camere, tabella prezzi (generata dal listino, mai scritta a mano), passaggi numerati, FAQ, CTA, mappa statica, avviso. Niente colori o font liberi, per non rompere il design e il contrasto.
- **Multilingua affiancato**: colonne IT | EN | ES | DE | FR. Quando l'italiano cambia, le altre lingue diventano "da aggiornare". Una **traduzione automatica proposta** (da rivedere) per ogni campo e un report delle traduzioni mancanti.
- **SEO per pagina e lingua**: title, description, slug, immagine OG. Quando uno slug cambia, il **redirect 301 è automatico**.
- **Dati globali scritti una volta sola**: telefono, email, orari reception, indirizzo, CIN, social. Si aggiornano ovunque (footer, contatti, JSON-LD).
- **Avvisi temporanei**, per esempio "Reception chiusa il 25/12, arrivi gestiti dal personale residente", con data di inizio e fine.
- **Bozze, pubblicazione programmata, storico delle versioni e ripristino**, con registro di chi ha cambiato cosa.
- **Controllo prima di pubblicare**: alt mancanti, titoli fuori ordine, link vuoti, testi troppo lunghi per il layout, traduzioni mancanti.

#### B. Libreria media

- Si carica un'immagine una volta sola e il sistema genera da solo le varianti AVIF, WebP e JPG, con **punto focale** per i ritagli.
- **Alt text obbligatorio in ogni lingua**, con un suggerimento automatico da rivedere.
- Inserimento automatico di autore e diritti nei metadati IPTC/XMP, come fa già il sito oggi.
- Avviso sulle immagini sotto la risoluzione minima, per evitare foto sgranate come quella del bagno.

#### C. Camere e inventario

- **Tipologie** con nome, descrizione, dotazioni, ospiti massimi, letti, foto, ordine e visibilità, in ogni lingua.
- **Unità fisiche** (le 44 camere) con numero, piano, tipologia, angolo cottura, accessibilità, vista sull'Arno e stato attivo / in manutenzione.
- **Tariffe per occupazione**: la "doppia uso singolo" diventa la tariffa a 1 ospite della doppia con angolo cottura (vedi §3, punto 3).
- **Dotazioni e servizi** da un elenco centrale con icone, riusati nelle schede e nel JSON-LD.

#### D. Listini, sconti % e promozioni (il motore prezzi)

L'idea è separare **i prezzi base** dalle **regole di sconto**. Così ogni sconto si esprime in %, si attiva e disattiva, ha una validità e lascia uno storico.

1. **Prezzo base a notte** per tariffa (tipologia × occupazione), con periodi di validità. Per esempio un "Listino 2027" in bozza, da approvare e poi pubblicare dal 1/1.
2. **Regola di durata**, scegliendo uno di due modelli:
   - **Modello "Pacchetti"** (quello di oggi): notte, settimana, mese. Il sistema combina i pacchetti nel modo più conveniente e **non fa mai pagare un soggiorno più lungo meno di uno più corto**.
   - **Modello "Sconto % per durata"**, più semplice da spiegare e da modificare. Per esempio: da 7 notti −20%, da 28 notti −55%, con un prezzo minimo a notte.
   - In entrambi i casi il sistema segnala gli **scalini** e le incoerenze (§3) prima di pubblicare.
3. **Periodi e stagioni**: ±% o un prezzo fisso per date. Utile per anno accademico ed estate, oppure per bloccare i prezzi durante un convegno.
4. **Convenzioni con enti e Dipartimenti**: −% riservato a un ente, con validità, tipologie ammesse e tetto di camere.
5. **Codici sconto e codici evento**: −% o −€, date di soggiorno e di prenotazione, numero di utilizzi, tipologie, durata minima. Il codice può anche solo "aprire" l'accesso alla prenotazione diretta, come oggi su TeamSystem.
6. **Regole di combinazione**:
   - priorità tra le regole;
   - per ogni regola, se è cumulabile con le altre;
   - **tetto massimo di sconto totale** (per esempio mai oltre il −60%);
   - arrotondamento all'euro.
7. **Extra**: colazione per gruppi (8 € a persona al giorno), posto auto (5 posti, con disponibilità), eventuali pulizie extra o cambio biancheria.
8. **Imposta di soggiorno** calcolata automaticamente (2,50 €, tetto di 3 o 5 notti a seconda del periodo, con la Pasqua calcolata) ed **esenzioni configurabili**. Va sempre mostrata separata dal prezzo.
9. **IVA 10%** inclusa nei prezzi mostrati, con scorporo nel preventivo e in fattura.
10. **Simulatore** nel pannello: si inseriscono date, tariffa, ospiti ed eventuale codice e si ottiene il dettaglio riga per riga. È lo stesso motore che calcola i prezzi sul sito e nei preventivi, quindi **un solo calcolo per tutti**.
11. **Approvazione e storico dei listini**: le modifiche ai prezzi passano da "bozza" ad "approvato" (eventualmente dall'Università) a "pubblicato", e restano nel registro.

Sul sito pubblico questo diventa:

- **stima del prezzo in tempo reale** nel modulo di richiesta ("10 notti in singola: circa 314 € + imposta di soggiorno 12,50 €", fuori dal periodo novembre–Pasqua);
- badge chiari ("−25% da 7 notti", "da 18 €/notte per soggiorni di un mese");
- tabella prezzi **generata dal listino** in tutte le lingue.

#### E. Richieste e preventivi (un piccolo CRM per la reception)

- Il modulo di oggi (autocertificazione, documento, firma) salva la richiesta in un **archivio protetto**. Continua a inviare l'email a info@ e quindi **la copia all'Università**.
- **Lista delle richieste a colonne**:

  ```
  Nuova → In verifica → Preventivo inviato → Confermata (pagata) → Registrata in TeamSystem → Arrivata / Chiusa
                                           ↘ Scaduta / Rifiutata
  ```

- Il preventivo è **già calcolato dal motore prezzi**. La reception lo controlla, lo corregge se serve (con il motivo) e lo invia con un clic:
  - PDF nella lingua dell'ospite;
  - email da modello;
  - **link di pagamento della prima notte** (Stripe, Nexi o PayPal, da scegliere);
  - scadenza del preventivo e promemoria automatici.
- Quando il pagamento arriva, la richiesta passa a "Confermata", partono le email di conferma e le istruzioni d'arrivo, e c'è l'**orario d'arrivo** per organizzare il check-in notturno.
- **Conservazione automatica**: i documenti vengono cancellati dopo X giorni e le richieste dopo 12 mesi, come dice già l'informativa.
- Ricerca, filtri, note interne ed esportazione CSV.

#### F. Portale per i Dipartimenti

- Accesso con email `@unipi.it` (magic link, senza password).
- **Dati di fatturazione PA**: codice univoco ufficio, CIG/CUP, split payment, PEC.
- **Richiesta per più camere e più ospiti**, con caricamento della rooming list in CSV.
- Preventivo intestato all'ente, caricamento del **buono d'ordine**, storico e documenti.
- **Generazione autonoma dei codici evento** per i propri ospiti, con tariffa in convenzione, scadenza e tetto di camere.

#### G. Integrazione con TeamSystem Hospitality (il gestionale)

**Il PMS non va sostituito.** Gestisce già l'operativo di legge (schedine alla Questura, statistiche ISTAT, imposta di soggiorno, fatturazione), che sarebbe costoso e rischioso rifare. Tre livelli possibili, **in base alle API che TeamSystem mette a disposizione** (da verificare con loro):

| Livello | Cosa fa | Pro | Contro |
|---|---|---|---|
| 0. Nessuna integrazione | Le prenotazioni confermate si inseriscono a mano in TeamSystem; nel pannello si spunta "registrata" | Subito fattibile | Doppio inserimento; i listini vanno tenuti allineati a mano anche nel booking engine |
| 1. Lettura | Il sito legge disponibilità e tariffe da TeamSystem | Disponibilità reale sul sito | Il listino lo comanda TeamSystem: gli sconti vanno configurati lì |
| 2. Bidirezionale | Le prenotazioni confermate vengono scritte in TeamSystem | Nessun doppio inserimento | Dipende completamente dalle API e dai costi del fornitore |

**Decisione chiave:** chi è la **fonte unica dei prezzi**, il nuovo pannello o TeamSystem? Il booking engine "con codice" deve mostrare gli stessi prezzi del sito, quindi due listini indipendenti non devono esistere.

#### H. Utenti, ruoli e controllo

| Ruolo | Cosa può fare |
|---|---|
| **Amministratore** (Ballarò) | Tutto, compresi listini, utenti e impostazioni |
| **Reception** | Richieste, preventivi, disponibilità, avvisi |
| **Redattore** | Testi, foto, FAQ (non i prezzi) |
| **Revisore UniPi** | Sola lettura su richieste, listini e registro modifiche (se l'Università lo vuole) |
| **Dipartimento** | Solo le proprie richieste e i propri codici |

Più l'autenticazione a due fattori per i ruoli interni e un **registro immutabile** delle modifiche a prezzi e sconti.

#### I. Report

- Richieste ricevute e tasso di conversione in prenotazioni.
- Tempo di risposta della reception.
- Distribuzione per durata, tipologia, provenienza e Dipartimento.
- Ricavo stimato e sconti concessi (quanto "costa" ogni convenzione).
- Le statistiche di visita, se servono, vanno fatte **lato server e senza cookie**, per non introdurre il banner.

### 6.3 Idee extra da valutare

- Una **mappa statica** generata e ospitata sul sito, con link a OpenStreetMap. Resta senza terze parti.
- Una **pagina "Accessibilità della struttura"**: ascensore, camere accessibili, percorsi, parcheggio. Oggi manca del tutto.
- **Nuovo servizio fotografico**: le foto attuali sono del 2014 e poche per tipologia.
- Una **guida dell'ospite digitale** (pagina privata dopo la conferma): codice Wi-Fi, regole della casa, raccolta differenziata, lavanderia, check-out.
- **Pre-check-in online**: i dati del documento arrivano già dal modulo, quindi la registrazione all'arrivo diventa più rapida.
- Un **FAQPage** e un `Offer` per tipologia nel JSON-LD, generati in automatico.
- Collegamento alle **pagine UniPi** sull'accoglienza (international welcome desk e simili). È anche una fonte di traffico qualificato.

---

## 7. Architetture possibili

| Opzione | Descrizione | Pro | Contro |
|---|---|---|---|
| **A. Astro + headless CMS SaaS** (Storyblok, Sanity…) + piccolo backend per i preventivi | Contenuti nel CMS SaaS; prezzi e richieste in un backend a parte | Editor visuale pronto, tempi brevi per i contenuti | Due sistemi da integrare; canone; il CMS non sa niente di prezzi e sconti; da verificare server UE e conformità alla CSP |
| **B. Piattaforma su misura** ⭐ | **Front-end Astro riusato** (i componenti esistono già) + database **Postgres UE** + pannello di gestione unico (contenuti, camere, listini, richieste, Dipartimenti); la pubblicazione rigenera il sito in pochi secondi; motore prezzi e modulo come API | Una sola fonte di verità; motore prezzi nativo; design e accessibilità intatti; nessun canone CMS | Più sviluppo iniziale; serve manutenzione |
| **B-bis. Come B, con CMS open-source** (Payload o Directus) | Il CMS dà già editor, versioni, lingue e ruoli; motore prezzi e workflow come estensioni | Riduce molto lo sviluppo dell'editor | Si dipende dal CMS e dalle sue scelte; per Directus va verificata la licenza (BSL) |
| C. WordPress + plugin di prenotazione | Tema e plugin | "Familiare" ai redattori | **Sconsigliato**: si perdono sicurezza, prestazioni, accessibilità e "zero terze parti"; plugin pesanti; aggiornamenti continui |
| D. Tutto su TeamSystem | Booking engine per tutti, il sito solo vetrina | Fonte unica dei prezzi | Non gestisce autocertificazione e documento; l'editing del sito resta irrisolto |

**Raccomandazione iniziale:** l'**opzione B**, o B-bis se si vuole ridurre lo sviluppo dell'editor.

- **Pubblico:** Astro statico, quasi identico a oggi. Riusa i componenti, quindi il rischio di regressioni su design e accessibilità è vicino allo zero.
- **Dati:** Postgres in regione UE, con storage privato e cifrato per i documenti d'identità, link temporanei per scaricarli e backup.
- **Pannello:** un'app web separata (per esempio `admin.residence.pi.it`) con login, ruoli e due fattori.
- **Servizi:** email transazionali da un fornitore UE, generazione dei PDF, link di pagamento.
- **Hosting:** in UE. **Va riscritta l'informativa privacy**, perché oggi dice che sito, modulo e posta stanno su server di Ballarò e che i documenti vengono cancellati subito. Servono anche gli accordi di trattamento dati con i fornitori.

---

## 8. Bozza del modello dati

```text
locales(code)                                   -- it, en, es, de, fr
pages(id, key, template, status, published_at)
page_i18n(page_id, locale, slug, title, meta_title, meta_description, og_image_id, blocks jsonb, translation_status)
redirects(from_path, to_path, code)
site_settings(key, value_i18n jsonb)            -- telefono, orari reception, indirizzo, CIN, social…
notices(id, text_i18n, starts_at, ends_at, severity)
media(id, file, width, height, focal_x, focal_y, author, rights, created_at)
media_i18n(media_id, locale, alt, caption)

room_types(id, key, max_guests, beds, has_kitchenette, sort, visible)
room_types_i18n(room_type_id, locale, name, short, description, slug)
amenities(id, key, icon) + amenities_i18n + room_type_amenities
rooms(id, number, floor, room_type_id, accessible, notes, active)          -- le 44 unità fisiche
rate_plans(id, room_type_id, occupancy, key)    -- es. doppia AC × 1 ospite = "doppia uso singolo"

price_lists(id, name, valid_from, valid_to, status[draft|approved|published], approved_by, approved_at)
base_prices(price_list_id, rate_plan_id, nightly, weekly, monthly)
los_rules(price_list_id, mode[packages|percent], min_nights, discount_pct, min_nightly)
season_rules(id, name, date_from, date_to, adjustment_type[pct|fixed], value, rate_plan_ids[])
discounts(id, kind[agreement|promo_code|event_code|group], code, value_type[pct|amount], value,
          stay_from, stay_to, book_from, book_to, min_nights, rate_plan_ids[], max_uses,
          organization_id, priority, stackable, active)
discount_caps(max_total_pct)
extras(id, key, price, unit[per_person_night|per_night|per_stay], capacity)       -- colazione gruppi, parcheggio
tourist_tax_rules(amount, cap_nights_low, cap_nights_high, low_season_def, exemptions jsonb)

organizations(id, name, type[department|other], billing jsonb)                     -- codice univoco, CIG, split payment
users(id, email, role, organization_id, mfa)

requests(id, locale, status, guest jsonb, stay jsonb, role, reason, rate_plan_id, rooms, adults, children,
         signature_name, declaration_pdf, created_at, retention_until)
request_documents(request_id, storage_path, purge_at)                               -- cifrati, cancellati automaticamente
quotes(id, request_id, lines jsonb, subtotal, discounts, tourist_tax, vat, total, deposit, expires_at, pdf_path, sent_at)
payments(id, quote_id, provider, amount, status, paid_at)
pms_sync(request_id, teamsystem_ref, synced_at)
audit_log(id, user_id, entity, entity_id, action, diff jsonb, at)
email_templates(key, locale, subject, body)
```

---

## 9. Roadmap a fasi (proposta)

| Fase | Contenuto | Dimensione |
|---|---|---|
| **0. Interventi rapidi** (indipendenti dal rifacimento) | Aggiornare o migrare il server (PHP 8.3+, sistema operativo supportato); togliere `X-Powered-By`; tipo MIME AVIF; `lastmod` nella sitemap; brotli; aggiungere i contenuti mancanti (accessibilità fisica, check-out, animali, fumo) | S |
| **1. Contenuti modificabili** | Database, pannello, editor a blocchi, media, lingue; migrazione automatica delle 100 pagine attuali (il testo si estrae dal sito statico); Astro legge i dati e si rigenera alla pubblicazione | M |
| **2. Camere, listini e sconti** | Tipologie, unità, tariffe per occupazione, motore prezzi con regole %, simulatore; tabelle prezzi e JSON-LD generati; stima del prezzo nel modulo | M |
| **3. Richieste, preventivi e pagamenti** | Archivio richieste, lista a colonne, preventivo PDF, link di pagamento della prima notte, email da modello, conservazione automatica, nuova informativa privacy | M–L |
| **4. Portale Dipartimenti** | Login `@unipi.it`, dati di fatturazione PA, rooming list, codici evento e convenzioni | M |
| **5. TeamSystem e report** | Integrazione al livello possibile (0, 1 o 2), report e indicatori | da definire dopo la verifica delle API |
| **Trasversale** | Nuovo servizio fotografico; nuova dichiarazione di accessibilità; test con axe-core e da tastiera a ogni rilascio | — |

---

## 10. Domande aperte (da chiarire con Ballarò e l'Università)

1. **Chi decide?** Il committente è Ballarò, ma l'Università deve approvare design, hosting e fornitori? Ci sono vincoli di gara o di MePA?
2. **Le tariffe sono fissate nel contratto di concessione?** Ballarò può cambiarle liberamente o servono approvazioni? Da questo dipende se serve il flusso "bozza → approvato".
3. **TeamSystem Hospitality:** quale modulo è attivo (PMS, booking engine, channel manager)? **Ha API utilizzabili?** Con quali costi? Dove sono configurate oggi le tariffe del booking engine "con codice"?
4. **La regola per durate non "tonde"** (10, 20, 45 notti): come la applica oggi la reception? Pacchetti o proporzione? 1 mese vuol dire 30 notti o mese di calendario?
5. **Che tipo di sconti vogliono davvero?** Per durata, convenzioni per ente, codici evento, stagionalità, gruppi? Ci sono **tetti** allo sconto?
6. **Il pagamento online della prima notte oggi:** con quale sistema avviene (link TeamSystem, POS virtuale, bonifico)?
7. **Fatturazione:** chi la emette (TeamSystem o altro)? Come funziona oggi con i Dipartimenti (fattura elettronica PA, split payment)?
8. **Conservazione dei dati:** si accetta di salvare le richieste in un archivio, anziché solo nell'email, in cambio del flusso automatico? Chi aggiorna l'informativa?
9. **Hosting:** si resta sul server di Ballarò, aggiornato, o si passa a un cloud in UE? L'Università ha requisiti propri?
10. **Chi userà il pannello**, quante persone e con che competenze? Questo decide quanto deve essere "visuale" l'editor.
11. **Lingue:** chi rivede le traduzioni? Va bene una traduzione automatica da rivedere?
12. **Foto:** c'è budget per un nuovo servizio fotografico?

---

## Appendice: metodo

- Copia completa dello stesso dominio a partire dalla home, da `robots.txt` e da `sitemap.xml`: 522 URL in tutto (121 pagine HTML, 267 immagini, font, CSS, JS).
- Estrazione di titoli, meta, testo, form, immagini e alt per tutte le pagine italiane; confronto dei prezzi tra le 5 lingue.
- Intestazioni HTTP di pagine, asset ed endpoint `/api/richiesta/` (che risponde 405 a GET e accetta solo POST).
- Screenshot a pagina intera con Chromium a 1280×800 e 390×844 di home, camere, scheda singola, tariffe, richiesta e prenota.
- Calcolo degli sconti impliciti e simulazioni di prezzo con 1 mese = 30 notti.
- Le foto del sito sono di proprietà di Società Cooperativa Ballarò ("riproduzione vietata"): **non sono state copiate nel repository**.

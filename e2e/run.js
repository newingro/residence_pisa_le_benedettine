/* Verifiche end-to-end e di accessibilità sul sito avviato da e2e/start.sh.
   Uso: node e2e/run.js [base_url] [mailpit_url]
   Esito: e2e/output/report.json + screenshot. Esce con codice 1 se una verifica fallisce. */
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const RUN = Date.now().toString(36);
const BASE = process.argv[2] || "http://localhost:8001";
const MAILPIT = process.argv[3] || "http://127.0.0.1:8025";
const OUT = path.join(__dirname, "output");
fs.mkdirSync(OUT, { recursive: true });
const AXE = fs.readFileSync(path.join(__dirname, "node_modules/axe-core/axe.min.js"), "utf8");
const results = { checks: [], axe: {} };

function check(name, ok, detail = "") {
  results.checks.push({ name, ok: !!ok, detail });
  console.log(`${ok ? "OK  " : "FAIL"} ${name}${detail ? " · " + detail : ""}`);
}

async function mailpit(query) {
  const res = await fetch(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(query)}`);
  return (await res.json()).messages || [];
}

function isoDays(days) {
  const d = new Date();
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

async function noHorizontalScroll(page) {
  return page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
}

async function runAxe(page, label) {
  await page.addScriptTag({ content: AXE });
  const r = await page.evaluate(async () =>
    await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] } })
  );
  results.axe[label] = {
    violations: r.violations.map(v => ({ id: v.id, impact: v.impact, help: v.help, nodes: v.nodes.slice(0, 5).map(n => n.target.join(" ")) })),
    passes: r.passes.length,
    incomplete: r.incomplete.map(v => v.id),
  };
  return r.violations;
}

(async () => {
  const browser = await chromium.launch();

  // --- 1. Studentessa a 360 px -------------------------------------------------------------
  const mobile = await browser.newContext({ viewport: { width: 360, height: 780 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true, bypassCSP: true });
  let page = await mobile.newPage();
  await page.goto(BASE + "/", { waitUntil: "networkidle" });
  check("360px: home senza scroll orizzontale", await noHorizontalScroll(page));
  check("360px: check-in 07:00–23:00 visibile in home", await page.getByText("07:00–23:00").first().isVisible());
  const homeRow = page.locator("#tariffe-home tbody tr").first();
  const homeText = (await homeRow.innerText()).replace(/\s+/g, " ");
  check("360px: tre tariffe della singola leggibili in home",
    homeText.includes("Notte 41,16 €") && homeText.includes("Settimana 215,60 €") && homeText.includes("Mese 539,00 €"), homeText);
  await page.screenshot({ path: path.join(OUT, "360-home.png"), fullPage: false });
  await page.getByRole("link", { name: "Camere e tariffe" }).first().click();
  await page.waitForLoadState("networkidle");
  check("360px: pagina camere senza scroll orizzontale", await noHorizontalScroll(page));
  const card = page.locator("article.room-card", { has: page.getByRole("heading", { name: "Singola", exact: true }) });
  const cardText = (await card.innerText()).replace(/\s+/g, " ");
  check("360px: scheda Singola con periodo, prezzo e unità vicini", /Notte 41,16 €.*Settimana 215,60 €.*Mese 539,00 €/.test(cardText), cardText.slice(0, 160));
  await page.screenshot({ path: path.join(OUT, "360-camere.png"), fullPage: true });
  await card.getByRole("link", { name: /Richiedi questa camera/ }).click();
  await page.waitForLoadState("networkidle");
  check("Il pulsante della scheda preseleziona la tipologia", (await page.locator("#id_preferred_room").inputValue()) === "singola");
  check("360px: check-in visibile nel modulo", await page.locator(".info-strip").getByText("07:00–23:00").isVisible());
  // Errori comprensibili vicino ai campi, sommario a fuoco.
  await page.waitForTimeout(3200);
  await Promise.all([page.waitForNavigation(), page.getByRole("button", { name: "Invia la richiesta" }).click()]);
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(300);
  const focusedSummary = await page.evaluate(() => document.activeElement && document.activeElement.hasAttribute("data-error-summary"));
  check("Errori: sommario messo a fuoco dopo l'invio", focusedSummary);
  check("Errori: messaggio vicino al campo nome", await page.locator("#id_full_name-errore").isVisible());
  check("Errori: campo marcato aria-invalid", (await page.locator("#id_full_name").getAttribute("aria-invalid")) === "true");
  await page.screenshot({ path: path.join(OUT, "360-errori.png"), fullPage: false });
  await page.fill("#id_full_name", "Giulia Bianchi");
  await page.fill("#id_email", `giulia.${RUN}@studenti.unipi.it`);
  await page.selectOption("#id_category", "studente");
  await page.fill("#id_affiliation", "Dipartimento di Fisica");
  await page.fill("#id_arrival", isoDays(20));
  await page.fill("#id_departure", isoDays(27));
  await page.check("#id_privacy");
  await page.waitForTimeout(3200);
  await Promise.all([page.waitForNavigation(), page.getByRole("button", { name: "Invia la richiesta" }).dblclick()]);
  await page.waitForLoadState("networkidle");
  const success = page.locator("#esito");
  const reference = (await success.locator(".reference").innerText()).trim();
  check("Richiesta registrata con riferimento", /^BEN-\d{4}-\d{5}$/.test(reference), reference);
  check("Conferma distinta dall'accettazione del soggiorno", (await success.innerText()).includes("non è ancora una conferma di soggiorno"));
  check("Check-in visibile nella conferma", (await success.innerText()).includes("07:00–23:00"));
  await page.screenshot({ path: path.join(OUT, "360-conferma.png"), fullPage: false });

  // --- 2. Referente di dipartimento a 360 px --------------------------------------------------
  await page.goto(BASE + "/", { waitUntil: "networkidle" });
  const toggle = page.locator("[data-nav-toggle]");
  check("Menu mobile: pulsante visibile e chiuso", (await toggle.isVisible()) && (await toggle.getAttribute("aria-expanded")) === "false");
  await toggle.click();
  check("Menu mobile: aperto con aria-expanded", (await toggle.getAttribute("aria-expanded")) === "true");
  await page.locator("#menu-principale").getByRole("link", { name: "Per i dipartimenti" }).click();
  await page.waitForLoadState("networkidle");
  const pec = page.locator(".pec-address").first();
  check("Dipartimenti: PEC corretta in chiaro", (await pec.innerText()).trim() === "lebenedettine@legalmail.it");
  await mobile.grantPermissions(["clipboard-read", "clipboard-write"]).catch(() => {});
  await page.getByRole("button", { name: "Copia PEC" }).first().click();
  await page.waitForTimeout(400);
  check("Dipartimenti: copia della PEC annunciata", (await page.locator(".copy-status").first().innerText()).includes("lebenedettine@legalmail.it"));
  check("Dipartimenti: check-in visibile", await page.locator(".info-strip").getByText("07:00–23:00").isVisible());
  await page.fill("#id_department", "Dipartimento di Ingegneria dell'Informazione");
  await page.fill("#id_contact_name", "Marco Verdi");
  await page.fill("#id_email", "marco.e2e@unipi.it");
  await page.fill("#id_arrival", isoDays(40));
  await page.fill("#id_departure", isoDays(44));
  await page.fill("#id_guests", "5");
  await page.fill("#id_rooms", "3");
  await page.check("input[name=preferences][value=singola]");
  await page.check("#id_eligibility");
  await page.check("#id_privacy");
  await page.waitForTimeout(3200);
  await Promise.all([page.waitForNavigation(), page.getByRole("button", { name: "Invia la richiesta" }).click()]);
  await page.waitForLoadState("networkidle");
  const deptRef = (await page.locator("#esito .reference").innerText()).trim();
  check("Dipartimento: richiesta multi-camera registrata", /^BEN-/.test(deptRef), deptRef);
  await page.screenshot({ path: path.join(OUT, "360-dipartimenti.png"), fullPage: false });

  // Notifiche nel raccoglitore locale (il worker E2E è attivo).
  await page.waitForTimeout(3500);
  const notif = await mailpit(`subject:"${reference}"`);
  check("Mailpit: notifica alla casella operativa", notif.some(m => m.To.some(t => t.Address === "lebenedettine@siglobal.it")), `${notif.length} messaggi`);
  const receipts = await mailpit(`to:giulia.${RUN}@studenti.unipi.it`);
  check("Mailpit: una sola ricevuta al richiedente (doppio clic)", receipts.length === 1, `${receipts.length}`);

  // --- 3. Riflusso a 320 px (equivalente a ingrandimento 400 %) ----------------------------
  const narrow = await browser.newContext({ viewport: { width: 320, height: 640 } });
  const np = await narrow.newPage();
  const publicPages = ["/", "/camere-e-tariffe/", "/galleria/", "/come-arrivare/", "/dipartimenti/", "/richiedi-disponibilita/",
    "/contatti/", "/domande-frequenti/", "/newsletter/"];
  for (const p of publicPages) {
    await np.goto(BASE + p, { waitUntil: "networkidle" });
    check(`320px: nessuno scroll orizzontale su ${p}`, await noHorizontalScroll(np));
  }
  await narrow.close();

  // --- 4. Tastiera, focus e visualizzatore della galleria (desktop) --------------------------
  const desktop = await browser.newContext({ viewport: { width: 1280, height: 900 }, bypassCSP: true });
  page = await desktop.newPage();
  await page.goto(BASE + "/", { waitUntil: "networkidle" });
  await page.keyboard.press("Tab");
  const firstFocus = await page.evaluate(() => document.activeElement.textContent.trim());
  check("Tastiera: primo elemento è il collegamento «Vai al contenuto»", firstFocus === "Vai al contenuto");
  const outline = await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle);
  check("Tastiera: focus visibile", outline !== "none", outline);
  await page.keyboard.press("Enter");
  check("Tastiera: il salto porta al contenuto", await page.evaluate(() => document.activeElement.id === "contenuto"));
  await page.goto(BASE + "/galleria/", { waitUntil: "networkidle" });
  const opener = page.locator("a[data-gallery-item]").first();
  await opener.focus();
  await page.keyboard.press("Enter");
  const dialog = page.locator("dialog[data-lightbox]");
  check("Galleria: visualizzatore aperto da tastiera", await dialog.evaluate(d => d.open));
  check("Galleria: focus sul pulsante Chiudi", await page.evaluate(() => document.activeElement.hasAttribute("data-lightbox-close")));
  const counter1 = await page.locator("[data-lightbox-counter]").innerText();
  await page.keyboard.press("ArrowRight");
  const counter2 = await page.locator("[data-lightbox-counter]").innerText();
  check("Galleria: freccia destra passa alla foto successiva", counter1 !== counter2, `${counter1} → ${counter2}`);
  check("Galleria: controlli visibili", await page.getByRole("button", { name: "Successiva" }).isVisible());
  await page.screenshot({ path: path.join(OUT, "1280-galleria-visualizzatore.png") });
  await page.keyboard.press("Escape");
  check("Galleria: Esc chiude il visualizzatore", !(await dialog.evaluate(d => d.open)));
  check("Galleria: il focus torna alla miniatura", await page.evaluate(() => document.activeElement.hasAttribute("data-gallery-item")));
  check("Galleria: foto della città distinte", (await page.locator(".gallery-kind--citta").textContent()).includes("non è il residence"));
  await page.goto(BASE + "/camere-e-tariffe/", { waitUntil: "networkidle" });
  check("Desktop: tabella confrontabile con intestazioni", (await page.locator("#tariffe-blocco thead th").count()) === 4);
  await page.screenshot({ path: path.join(OUT, "1280-camere.png"), fullPage: true });
  await page.goto(BASE + "/", { waitUntil: "networkidle" });
  await page.screenshot({ path: path.join(OUT, "1280-home.png"), fullPage: true });

  // --- 5. Scansioni axe-core (WCAG 2.0/2.1/2.2 A e AA) -----------------------------------------
  let total = 0;
  for (const [ctx, tag] of [[mobile, "360"], [desktop, "1280"]]) {
    const p = await ctx.newPage();
    for (const url of publicPages) {
      await p.goto(BASE + url, { waitUntil: "networkidle" });
      const v = await runAxe(p, `${tag} ${url}`);
      total += v.length;
      check(`axe ${tag}px ${url}`, v.length === 0, v.map(x => `${x.id}(${x.nodes.length})`).join(", "));
    }
    await p.close();
  }
  // Stato di errore del modulo.
  const ep = await desktop.newPage();
  await ep.goto(BASE + "/richiedi-disponibilita/", { waitUntil: "networkidle" });
  await ep.waitForTimeout(3200);
  await Promise.all([ep.waitForNavigation(), ep.getByRole("button", { name: "Invia la richiesta" }).click()]);
  await ep.waitForLoadState("networkidle");
  const ev = await runAxe(ep, "1280 modulo con errori");
  check("axe modulo con errori", ev.length === 0, ev.map(x => x.id).join(", "));

  fs.writeFileSync(path.join(OUT, "report.json"), JSON.stringify(results, null, 2));
  await browser.close();
  const failed = results.checks.filter(c => !c.ok);
  console.log(`\n${results.checks.length - failed.length}/${results.checks.length} verifiche superate`);
  process.exit(failed.length ? 1 : 0);
})();

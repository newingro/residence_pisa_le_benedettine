/* Residence Le Benedettine · comportamenti minimi, tutti con alternativa senza JavaScript. */
(function () {
  "use strict";
  document.documentElement.classList.add("js");

  /* Menu mobile: pulsante di apertura con stato annunciato. */
  var toggle = document.querySelector("[data-nav-toggle]");
  var nav = document.getElementById("menu-principale");
  if (toggle && nav) {
    var label = toggle.querySelector("[data-nav-label]");
    var setOpen = function (open) {
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      nav.setAttribute("data-open", open ? "true" : "false");
      if (label) label.textContent = open ? "Chiudi" : "Menu";
    };
    setOpen(false);
    toggle.addEventListener("click", function () {
      setOpen(toggle.getAttribute("aria-expanded") !== "true");
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && toggle.getAttribute("aria-expanded") === "true") {
        setOpen(false);
        toggle.focus();
      }
    });
  }

  /* Copia della PEC negli appunti, con conferma annunciata ai lettori di schermo. */
  document.querySelectorAll("[data-copy]").forEach(function (button) {
    button.hidden = false;
    button.addEventListener("click", function () {
      var source = document.getElementById(button.getAttribute("data-copy"));
      var status = document.getElementById(button.getAttribute("data-copy-status"));
      if (!source) return;
      var text = source.textContent.trim();
      var done = function () { if (status) status.textContent = "PEC copiata negli appunti: " + text; };
      var fallback = function () {
        selectText(source);
        var copied = false;
        try { copied = document.execCommand("copy"); } catch (e) { copied = false; }
        if (copied) { done(); } else if (status) { status.textContent = "PEC selezionata: premi Ctrl+C (o Cmd+C) per copiarla: " + text; }
      };
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(done, fallback);
      } else {
        fallback();
      }
    });
  });
  function selectText(node) {
    var range = document.createRange();
    range.selectNodeContents(node);
    var sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
  }

  /* Moduli: sommario errori a fuoco e protezione dai doppi clic. */
  var summary = document.querySelector("[data-error-summary]");
  if (summary) summary.focus();
  document.querySelectorAll("form[data-single-submit]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (form.getAttribute("data-submitting") === "true") {
        event.preventDefault();
        return;
      }
      form.setAttribute("data-submitting", "true");
      form.querySelectorAll("button[type=submit]").forEach(function (btn) {
        btn.setAttribute("aria-disabled", "true");
        var text = btn.getAttribute("data-busy-label");
        if (text) btn.textContent = text;
      });
    });
  });

  /* Partenza: minimo il giorno dopo l'arrivo scelto. */
  var arrival = document.getElementById("id_arrival");
  var departure = document.getElementById("id_departure");
  if (arrival && departure) {
    arrival.addEventListener("change", function () {
      if (!arrival.value) return;
      var d = new Date(arrival.value + "T12:00:00");
      d.setDate(d.getDate() + 1);
      departure.min = d.toISOString().slice(0, 10);
    });
  }

  /* Galleria: visualizzatore con controlli visibili, tastiera, Esc e ritorno del focus. */
  var dialog = document.querySelector("[data-lightbox]");
  if (dialog && typeof dialog.showModal === "function") {
    var img = dialog.querySelector("[data-lightbox-img]");
    var caption = dialog.querySelector("[data-lightbox-caption]");
    var counter = dialog.querySelector("[data-lightbox-counter]");
    var items = [];
    var index = 0;
    var opener = null;
    var show = function (i) {
      index = (i + items.length) % items.length;
      var item = items[index];
      img.src = item.getAttribute("href");
      img.alt = item.getAttribute("data-alt") || "";
      caption.textContent = item.getAttribute("data-caption") || "";
      counter.textContent = "Foto " + (index + 1) + " di " + items.length;
    };
    document.querySelectorAll("[data-gallery]").forEach(function (gallery) {
      var links = Array.prototype.slice.call(gallery.querySelectorAll("a[data-gallery-item]"));
      links.forEach(function (link, i) {
        link.setAttribute("role", "button");
        link.setAttribute("aria-haspopup", "dialog");
        link.addEventListener("click", function (event) {
          event.preventDefault();
          items = links;
          opener = link;
          show(i);
          dialog.showModal();
          dialog.querySelector("[data-lightbox-close]").focus();
        });
        link.addEventListener("keydown", function (event) {
          if (event.key === " ") { event.preventDefault(); link.click(); }
        });
      });
    });
    dialog.querySelector("[data-lightbox-prev]").addEventListener("click", function () { show(index - 1); });
    dialog.querySelector("[data-lightbox-next]").addEventListener("click", function () { show(index + 1); });
    dialog.querySelector("[data-lightbox-close]").addEventListener("click", function () { dialog.close(); });
    dialog.addEventListener("keydown", function (event) {
      if (event.key === "ArrowLeft") { event.preventDefault(); show(index - 1); }
      if (event.key === "ArrowRight") { event.preventDefault(); show(index + 1); }
    });
    dialog.addEventListener("close", function () {
      img.removeAttribute("src");
      if (opener) opener.focus();
    });
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog) dialog.close();
    });
  }
})();

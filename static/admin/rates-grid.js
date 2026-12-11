/* Anteprima del prezzo pubblico mentre si digita (il valore definitivo lo calcola il server). */
(function () {
  "use strict";
  var form = document.getElementById("rates-form");
  if (!form) return;
  var discountInput = form.querySelector("[data-discount]");
  function toCents(text) {
    var t = String(text || "").trim().replace(/€|\s/g, "");
    if (!t) return null;
    if (t.indexOf(",") >= 0) t = t.replace(/\./g, "").replace(",", ".");
    if (!/^\d+(\.\d{1,2})?$/.test(t)) return null;
    var parts = t.split(".");
    return parseInt(parts[0], 10) * 100 + (parts[1] ? parseInt((parts[1] + "0").slice(0, 2), 10) : 0);
  }
  function format(cents) {
    var euros = Math.floor(cents / 100).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    return euros + "," + String(cents % 100).padStart(2, "0") + " €";
  }
  function update() {
    var bp = toCents(discountInput.value);
    form.querySelectorAll("[data-base]").forEach(function (input) {
      var cell = form.querySelector('[data-net-for="' + input.id + '"] strong');
      var base = toCents(input.value);
      if (!cell) return;
      if (base === null || bp === null || bp > 10000) { cell.textContent = "—"; return; }
      cell.textContent = format(Math.floor((base * (10000 - bp) + 5000) / 10000));
    });
  }
  form.addEventListener("input", update);
})();

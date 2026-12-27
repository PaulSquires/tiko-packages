/* packages.tiko-lang.net: the theme toggle, copy buttons and the index page's filter. */
(function () {
  "use strict";
  var root = document.documentElement;

  document.querySelector("[data-theme-toggle]").addEventListener("click", function () {
    var now = root.getAttribute("data-theme") ||
      (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    var next = now === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    try { localStorage.setItem("tiko-theme", next); } catch (e) {}
  });

  document.querySelectorAll("[data-copy]").forEach(function (b) {
    b.addEventListener("click", function () {
      function say(t) { b.textContent = t; setTimeout(function () { b.textContent = "Copy"; }, 1600); }
      if (!navigator.clipboard) { say("Press Ctrl+C"); return; }
      navigator.clipboard.writeText(b.getAttribute("data-copy"))
        .then(function () { say("Copied"); }, function () { say("Copy failed"); });
    });
  });

  var q = document.getElementById("q");
  if (!q) return;
  var cards = [].slice.call(document.querySelectorAll("#list > li"));
  var none = document.getElementById("none"), count = document.getElementById("count");

  function filter() {
    var words = q.value.toLowerCase().split(/\s+/).filter(Boolean), n = 0;
    cards.forEach(function (c) {
      var ok = words.every(function (w) { return c.dataset.s.indexOf(w) >= 0; });
      c.hidden = !ok;
      if (ok) n++;
    });
    none.hidden = n > 0;
    count.textContent = (words.length ? n + " of " + cards.length : cards.length) +
      (cards.length === 1 ? " package" : " packages");
  }
  q.addEventListener("input", function () {
    filter();
    // The address follows the filter, so a search can be linked to.
    var v = q.value.trim();
    try { history.replaceState(null, "", v ? "?q=" + encodeURIComponent(v) : location.pathname); } catch (e) {}
  });
  q.value = new URLSearchParams(location.search).get("q") || q.value;
  filter();
})();

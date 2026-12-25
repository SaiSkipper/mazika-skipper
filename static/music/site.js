/* Small touches that need a script. Everything here is optional: without it, links and forms work the same. */
(function () {
  // The cover you click becomes the cover on the song's page (view transitions, where the browser has them).
  var chosen = null;
  document.addEventListener("click", function (event) {
    var link = event.target.closest(".song-card, .chart-row");
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (chosen) chosen.style.viewTransitionName = "";
    chosen = link.querySelector(".cover, .chart-cover");
    if (chosen) chosen.style.viewTransitionName = "cover";
  });
  // A reaction is saved without leaving the page. If that fails, the form is sent the ordinary way.
  document.addEventListener("submit", function (event) {
    var form = event.target.closest("[data-reactions]"), button = event.submitter;
    if (!form || !button || !window.fetch) return;
    event.preventDefault();
    if (form.dataset.busy) return;
    form.dataset.busy = "yes";
    var data = new FormData(form);
    data.set("kind", button.value);
    fetch(form.action, { method: "POST", body: data, headers: { Accept: "application/json" } }).then(function (answer) {
      if (!answer.ok || answer.redirected) throw new Error("HTTP " + answer.status);
      return answer.json();
    }).then(function (answer) {
      answer.reactions.forEach(function (item) {
        var one = form.querySelector('[value="' + item.kind + '"]');
        one.setAttribute("aria-pressed", String(item.mine));
        one.querySelector("[data-count]").textContent = item.count || "";
      });
      delete form.dataset.busy;
    }).catch(function () {
      var kind = document.createElement("input");
      kind.type = "hidden"; kind.name = "kind"; kind.value = button.value;
      form.append(kind);
      form.submit();
    });
  });

  // A song nobody has looked up yet: the server asks Apple for its cover once, and keeps the answer. One at a time.
  var missing = Array.prototype.slice.call(document.querySelectorAll("[data-find]"));
  (function next() {
    var type = missing.shift();
    if (!type || !window.fetch) return;
    fetch(type.dataset.find, { headers: { Accept: "application/json" } }).then(function (answer) { return answer.json(); }).then(function (song) {
      if (song.cover) {
        var image = new Image();
        image.alt = "";
        image.src = song.cover.replace("/1000x1000bb", "/600x600bb");
        image.onload = function () { type.replaceWith(image); };
      }
      next();
    }).catch(function () { /* the type stays; the next visitor tries again */ });
  })();

  // Coming back with the Back button, no cover keeps the name.
  addEventListener("pageshow", function () { if (chosen) chosen.style.viewTransitionName = ""; });
})();

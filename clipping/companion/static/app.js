// Approve, Fix later and Post. No internet calls: only this laptop's own address.
(function () {
  function post(url, body) {
    return fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, credentials: "same-origin",
                       body: JSON.stringify(body || {})}).then(function (r) {
      return r.json().then(function (j) { if (!r.ok) throw new Error(j.detail || r.statusText); return j; });
    });
  }
  function say(card, text) { var s = card.querySelector("[data-status]"); if (s) s.textContent = text; }
  var dlg = document.getElementById("ask");
  function ask(res, card, id) {
    document.getElementById("ask-text").textContent = res.text;
    var test = document.getElementById("ask-test");
    test.checked = res.test;
    var yes = document.getElementById("ask-yes"), no = document.getElementById("ask-no");
    yes.disabled = !res.can_send;
    function close() { yes.onclick = no.onclick = test.onchange = null; dlg.close(); }
    test.onchange = function () {          // the dry run changes with the test tick: look again
      post("/api/post/" + id, {test: test.checked}).then(function (r2) { res = r2; document.getElementById("ask-text").textContent = r2.text; yes.disabled = !r2.can_send; });
    };
    yes.onclick = function () {
      yes.disabled = true; say(card, "Sending… keep this page open.");
      post("/api/post/" + id, {confirm: true, token: res.token, test: test.checked}).then(function (r) {
        var bad = r.results.reduce(function (a, x) { return a.concat(x.errors); }, []);
        say(card, bad.length ? "Problem: " + bad.join("; ") : "✔ Sent");
      }).catch(function (e) { say(card, "Not sent: " + e.message); });
      close();
    };
    no.onclick = close;
    dlg.showModal();
  }
  document.addEventListener("click", function (e) {
    var b = e.target.closest("button[data-act]");
    if (!b) return;
    var card = b.closest("[data-id]"), id = card.dataset.id, act = b.dataset.act;
    if (act === "approve") {
      post("/api/review/" + id, {status: "approved"}).then(function () { say(card, "✔ Approved"); }).catch(function (e) { say(card, e.message); });
    } else if (act === "fix") {
      var note = window.prompt("What needs fixing? (shows in the Clip Editor)", "");
      if (note === null) return;
      post("/api/review/" + id, {status: "fix", note: note}).then(function () { say(card, "🔧 Fix later: " + note); }).catch(function (e) { say(card, e.message); });
    } else if (act === "post") {
      post("/api/post/" + id, {}).then(function (res) { ask(res, card, id); }).catch(function (e) { say(card, e.message); });
    }
  });
})();

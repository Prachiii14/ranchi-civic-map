(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var LABEL = { pothole: "Pothole or broken road", water: "Water-logging or leak", garbage: "Garbage not collected", streetlight: "Street light not working", drain: "Blocked drain or sewage", other: "Something else" };
  var TINT = { pothole: "#fee2e2", water: "#e0f2fe", garbage: "#ecfccb", streetlight: "#fef3c7", drain: "#ede9fe", other: "#e2e8f0" };
  var STATUS = { open: "Open", in_progress: "In progress", resolved: "Resolved" };
  var token = "", rows = [], tt, areas = {};

  function store(v) { try { if (v) sessionStorage.setItem("adm", v); else sessionStorage.removeItem("adm"); } catch (e) {} }
  function saved() { try { return sessionStorage.getItem("adm") || ""; } catch (e) { return ""; } }
  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; }
  function toast(m) { var n = $("toast"); n.textContent = m; n.classList.add("show"); clearTimeout(tt); tt = setTimeout(function () { n.classList.remove("show"); }, 2400); }
  function api(path, opts) {
    opts = opts || {}; opts.headers = Object.assign({ "x-admin-token": token }, opts.headers || {});
    return fetch(path, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) {
        if (!r.ok) { var e = new Error(typeof d.detail === "string" ? d.detail : "Something went wrong."); e.status = r.status; throw e; }
        return d;
      });
    });
  }

  function show(on) { $("login").hidden = on; $("panel").hidden = !on; $("logout").hidden = !on; }
  function logout(msg) {
    token = ""; store(""); show(false);
    var m = $("login-msg"); if (msg) { m.textContent = msg; m.hidden = false; } else m.hidden = true;
    $("token").value = "";
  }
  function load() {
    return api("/api/issues?limit=1000").then(function (d) { rows = d; render(); }).catch(function (e) {
      if (e.status === 401) logout("That token was not accepted."); else toast(e.message);
    });
  }
  function render() {
    var s = $("f-status").value, q = $("q").value.trim().toLowerCase();
    var list = rows.filter(function (i) { return (!s || i.status === s) && (!q || i.title.toLowerCase().indexOf(q) !== -1); });
    $("count").textContent = list.length + " of " + rows.length + " reports";
    var ul = $("list"); ul.textContent = "";
    list.forEach(function (i) {
      var li = el("li", "card admin-card" + (i.status === "resolved" ? " resolved" : ""));
      li.appendChild(el("h3", "", "#" + i.id + "  " + i.title));
      if (i.description) li.appendChild(el("p", "", i.description));
      if (i.response) { var rb = el("div", "response"); rb.appendChild(el("strong", "", "Current public reply")); rb.appendChild(el("p", "", i.response.text)); li.appendChild(rb); }
      if (i.has_photo) {
        var a = el("a", "thumb"); a.href = "/api/issues/" + i.id + "/photo"; a.target = "_blank"; a.rel = "noopener";
        var img = el("img"); img.src = a.href; img.alt = "Photo for report " + i.id; img.loading = "lazy"; a.appendChild(img); li.appendChild(a);
      }
      var meta = el("div", "meta");
      var tag = el("span", "tag", LABEL[i.category] || i.category); tag.style.background = TINT[i.category] || "#e2e8f0";
      if (i.not_fixed) meta.append(el("span", "warn", i.not_fixed + " say not fixed"));
      meta.append(tag, el("span", "", areas[i.area] ? areas[i.area].en : ""), el("span", "", i.upvotes + " supporting"), el("span", "", new Date(i.created_at).toLocaleString()));
      li.appendChild(meta);

      var noteRow = el("div", "row note-row");
      var note = el("input"); note.placeholder = "Public reply, shown on the report (optional)"; note.maxLength = 600; note.setAttribute("aria-label", "Public reply for report " + i.id);
      var saveNote = el("button", "btn", "Save reply"); saveNote.type = "button";
      noteRow.append(note, saveNote);
      li.appendChild(noteRow);

      function patch(status, okMsg) {
        var text = note.value.trim();
        return api("/api/issues/" + i.id, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: status, note: text }) })
          .then(function (r) { i.status = r.status; if (r.response) i.response = r.response; i.not_fixed = r.not_fixed; toast(okMsg); render(); });
      }
      saveNote.addEventListener("click", function () {
        if (!note.value.trim()) { toast("Write a reply first."); return; }
        patch(i.status, "Reply saved for report " + i.id).catch(function (e) { toast(e.message); });
      });

      var row = el("div", "row");
      var sel = el("select"); sel.setAttribute("aria-label", "Status of report " + i.id);
      Object.keys(STATUS).forEach(function (k) { var o = el("option", "", STATUS[k]); o.value = k; if (k === i.status) o.selected = true; sel.appendChild(o); });
      sel.addEventListener("change", function () {
        patch(sel.value, "Report " + i.id + " is now " + STATUS[sel.value])
          .catch(function (e) { toast(e.message); sel.value = i.status; });
      });
      var view = el("a", "btn", "View on map"); view.href = "/#issue-" + i.id; view.target = "_blank"; view.rel = "noopener";
      var del = el("button", "btn danger", "Delete"); del.type = "button";
      del.addEventListener("click", function () {
        if (!confirm("Delete report #" + i.id + " for good? This cannot be undone.")) return;
        api("/api/issues/" + i.id, { method: "DELETE" })
          .then(function () { rows = rows.filter(function (x) { return x.id !== i.id; }); toast("Deleted report " + i.id); render(); })
          .catch(function (e) { toast(e.message); });
      });
      row.append(sel, view, del);
      li.appendChild(row);
      ul.appendChild(li);
    });
  }
  function download() {
    var b = $("csv"); b.disabled = true;
    fetch("/api/admin/export.csv", { headers: { "x-admin-token": token } }).then(function (r) {
      if (!r.ok) throw new Error(r.status === 401 ? "Token not accepted." : "Could not download the file.");
      return r.blob();
    }).then(function (blob) {
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob); a.download = "ranchi-civic-reports.csv";
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
    }).catch(function (e) { toast(e.message); }).then(function () { b.disabled = false; });
  }
  function enter(tok) {
    token = tok;
    return api("/api/admin/check").then(function () { store(tok); show(true); return load(); })
      .catch(function (e) { logout(e.status === 401 ? "That token was not accepted." : "Could not reach the server. Try again."); });
  }

  $("login").addEventListener("submit", function (e) {
    e.preventDefault();
    var b = $("login-btn"); b.disabled = true;
    enter($("token").value.trim()).then(function () { b.disabled = false; });
  });
  $("csv").addEventListener("click", download);
  fetch("/api/meta").then(function (r) { return r.json(); }).then(function (m) { areas = m.areas || {}; }).catch(function () {});
  $("logout").addEventListener("click", function () { logout(""); });
  $("f-status").addEventListener("change", render);
  $("q").addEventListener("input", render);
  if (saved()) enter(saved());
})();

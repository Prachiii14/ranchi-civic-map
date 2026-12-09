(function () {
  "use strict";

  var COLORS = { pothole: "#ffc6e0", water: "#bfe3ff", garbage: "#fff29a", streetlight: "#cdbdff", drain: "#bff0d9", other: "#ffffff" };
  var STATUS_LABEL = { open: "Open", in_progress: "In progress", resolved: "Resolved" };
  var $ = function (id) { return document.getElementById(id); };

  var meta = { categories: {}, center: [23.3441, 85.3096], bbox: [23.2, 85.2, 23.5, 85.45] };
  var issues = [];
  var markers = {};
  var draft = null;       // {lat, lon, marker}
  var picking = false;
  var chosen = "";
  var heatOn = false, heatLayer = null;

  var map, layer, toastTimer;

  // ---------- helpers ----------
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;   // textContent only: user text is never parsed as HTML
    return n;
  }
  function toast(msg) {
    var t = $("toast");
    t.textContent = msg; t.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.classList.remove("show"); }, 2600);
  }
  function ago(iso) {
    var s = (Date.now() - new Date(iso).getTime()) / 1000;
    if (!isFinite(s) || s < 60) return "just now";
    if (s < 3600) return Math.floor(s / 60) + " min ago";
    if (s < 86400) return Math.floor(s / 3600) + " h ago";
    var d = Math.floor(s / 86400);
    return d + (d === 1 ? " day ago" : " days ago");
  }
  function api(path, opts) {
    return fetch(path, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (data) {
        if (!r.ok) { var e = new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again."); e.status = r.status; e.data = data; throw e; }
        return data;
      });
    });
  }

  // ---------- map ----------
  function icon(i) {
    return L.divIcon({ className: "", iconSize: [20, 20], iconAnchor: [10, 10],
      html: '<div class="pin ' + (i.status === "resolved" ? "resolved" : "") + '" style="background:' + (COLORS[i.category] || "#fff") + '"></div>' });
  }
  function initMap() {
    map = L.map("map", { zoomControl: true, scrollWheelZoom: true, tap: false }).setView(meta.center, 13);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "&copy; OpenStreetMap contributors" }).addTo(map);
    layer = L.layerGroup().addTo(map);
    map.on("click", function (e) { if (picking) placeDraft(e.latlng.lat, e.latlng.lng); });
  }
  function drawMarkers() {
    layer.clearLayers(); markers = {};
    issues.forEach(function (i) {
      var m = L.marker([i.lat, i.lon], { icon: icon(i), title: i.title, keyboard: true });
      m.on("click", function () { highlight(i.id); });
      m.addTo(layer);
      markers[i.id] = m;
    });
  }

  // ---------- list ----------
  function filtered() {
    var c = $("f-category").value, s = $("f-status").value;
    return issues.filter(function (i) { return (!c || i.category === c) && (!s || i.status === s); });
  }
  function render() {
    var list = $("list"), rows = filtered();
    list.textContent = "";
    $("empty").hidden = rows.length > 0;
    rows.forEach(function (i) {
      var li = el("li", "card" + (i.status === "resolved" ? " resolved" : ""));
      li.id = "issue-" + i.id;
      li.appendChild(el("h3", "", i.title));
      if (i.description) li.appendChild(el("p", "", i.description));

      var meta1 = el("div", "meta");
      var tag = el("span", "tag", meta.categories[i.category] || i.category);
      tag.style.background = COLORS[i.category] || "#fff";
      var st = el("span", "tag", STATUS_LABEL[i.status] || i.status);
      st.style.background = i.status === "resolved" ? "#bff0d9" : i.status === "in_progress" ? "#fff29a" : "#ffffff";
      meta1.append(tag, st, el("span", "", ago(i.created_at)));
      li.appendChild(meta1);

      var row = el("div", "row");
      var vote = el("button", "btn", (i.voted ? "Backed · " : "Back this · ") + i.upvotes);
      vote.type = "button"; vote.disabled = i.voted || i.status === "resolved";
      vote.setAttribute("aria-label", (i.voted ? "You backed this report. " : "Back this report. ") + i.upvotes + " people so far");
      vote.addEventListener("click", function () { upvote(i.id); });
      var show = el("button", "btn", "Show on map");
      show.type = "button";
      show.addEventListener("click", function () { focusIssue(i.id); });
      row.append(vote, show);
      li.appendChild(row);
      list.appendChild(li);
    });
    // markers follow the filters too
    layer.clearLayers();
    rows.forEach(function (i) { if (markers[i.id]) markers[i.id].addTo(layer); });
  }
  function renderStats(s) {
    var box = $("stats"); box.textContent = "";
    [["total", "Total", s.total], ["open", "Open", s.by_status.open], ["in_progress", "In progress", s.by_status.in_progress], ["resolved", "Resolved", s.by_status.resolved]]
      .forEach(function (x) { box.appendChild(el("span", "stat s-" + x[0], x[1] + " " + (x[2] || 0))); });
  }
  function focusIssue(id) {
    var i = issues.find(function (x) { return x.id === id; });
    if (!i) return;
    map.flyTo([i.lat, i.lon], Math.max(map.getZoom(), 16), { duration: 0.6 });
    $("map").scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
  function highlight(id) {
    var card = $("issue-" + id);
    if (!card) return;
    card.scrollIntoView({ behavior: "smooth", block: "center" });
    card.style.background = "#fff29a";
    setTimeout(function () { card.style.background = ""; }, 1200);
  }

  // ---------- data ----------
  function load() {
    return Promise.all([api("/api/issues"), api("/api/stats")]).then(function (r) {
      issues = r[0]; drawMarkers(); render(); renderStats(r[1]);
      if (heatOn) loadHeat();
    }).catch(function () { toast("Could not load reports. Check your connection and refresh."); });
  }
  function upvote(id) {
    api("/api/issues/" + id + "/upvote", { method: "POST" })
      .then(function () { toast("Thanks, your vote is counted."); return load(); })
      .catch(function (e) { toast(e.message); load(); });
  }
  function loadHeat() {
    api("/api/heat").then(function (cells) {
      if (heatLayer) map.removeLayer(heatLayer);
      var max = Math.max.apply(null, cells.map(function (c) { return c.count; }).concat(1));
      heatLayer = L.heatLayer(cells.map(function (c) { return [c.lat, c.lon, c.count / max]; }), { radius: 30, blur: 22, maxZoom: 16 });
      if (heatOn) heatLayer.addTo(map);
    });
  }

  // ---------- reporting ----------
  function setPicking(on) {
    picking = on;
    document.body.classList.toggle("picking", on);
    $("banner").hidden = !on;
  }
  function placeDraft(lat, lon) {
    if (draft && draft.marker) map.removeLayer(draft.marker);
    var m = L.marker([lat, lon], { draggable: true, icon: L.divIcon({ className: "", iconSize: [20, 20], iconAnchor: [10, 10], html: '<div class="pin draft"></div>' }) }).addTo(map);
    m.on("dragend", function () { var p = m.getLatLng(); draft.lat = p.lat; draft.lon = p.lng; showCoords(); });
    draft = { lat: lat, lon: lon, marker: m };
    setPicking(false);
    openForm();
  }
  function showCoords() { $("coords").textContent = "Pin at " + draft.lat.toFixed(5) + ", " + draft.lon.toFixed(5) + ". Drag the pin to adjust."; }
  function openForm() {
    showCoords();
    clearMsg();
    $("form").hidden = false;
    $("title").focus({ preventScroll: true });
  }
  function closeForm(keepText) {
    $("form").hidden = true;
    setPicking(false);
    if (draft && draft.marker) map.removeLayer(draft.marker);
    draft = null;
    if (!keepText) { $("title").value = ""; $("desc").value = ""; chosen = ""; paintCats(); }
  }
  function clearMsg() { $("msg").hidden = true; $("dup").hidden = true; }
  function showMsg(text) { var m = $("msg"); m.textContent = text; m.hidden = false; }
  function paintCats() {
    document.querySelectorAll("#cats .chip").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.key === chosen)); });
  }
  function buildCats() {
    var box = $("cats"); box.textContent = "";
    Object.keys(meta.categories).forEach(function (k) {
      var b = el("button", "chip", meta.categories[k]);
      b.type = "button"; b.dataset.key = k; b.setAttribute("aria-pressed", "false");
      b.addEventListener("click", function () { chosen = k; paintCats(); });
      box.appendChild(b);
    });
    var sel = $("f-category");
    Object.keys(meta.categories).forEach(function (k) { var o = el("option", "", meta.categories[k]); o.value = k; sel.appendChild(o); });
  }
  function submit(force) {
    if (!draft) { showMsg("Tap the map to place the pin."); return; }
    clearMsg();
    var btn = $("send"); btn.disabled = true;
    api("/api/issues", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ category: chosen, title: $("title").value, description: $("desc").value, lat: draft.lat, lon: draft.lon, force: !!force })
    }).then(function (created) {
      closeForm(false);
      toast("Report sent. Thank you.");
      return load().then(function () { focusIssue(created.id); });
    }).catch(function (e) {
      if (e.status === 409 && e.data && e.data.duplicate) {
        showMsg(e.message + ' It is called "' + e.data.duplicate.title + '".');
        $("dup").hidden = false;
        $("dup-vote").onclick = function () { var id = e.data.duplicate.id; closeForm(false); upvote(id); };
      } else { showMsg(e.message); }
    }).then(function () { btn.disabled = false; });
  }

  // ---------- wiring ----------
  function wire() {
    $("report-btn").addEventListener("click", function () {
      if (!$("form").hidden) return;
      setPicking(true);
      $("map").scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
    $("banner-cancel").addEventListener("click", function () { setPicking(false); });
    $("cancel").addEventListener("click", function () { closeForm(false); });
    $("form").addEventListener("submit", function (e) { e.preventDefault(); submit(false); });
    $("dup-force").addEventListener("click", function () { submit(true); });
    $("f-category").addEventListener("change", render);
    $("f-status").addEventListener("change", render);
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") { if (!$("form").hidden) closeForm(true); else setPicking(false); } });

    $("heat-toggle").addEventListener("click", function () {
      heatOn = !heatOn;
      this.setAttribute("aria-pressed", String(heatOn));
      if (heatOn) loadHeat(); else if (heatLayer) map.removeLayer(heatLayer);
    });
    $("locate").addEventListener("click", function () {
      if (!navigator.geolocation) { showMsg("Your browser cannot share its location. Tap the map instead."); return; }
      navigator.geolocation.getCurrentPosition(function (p) {
        map.flyTo([p.coords.latitude, p.coords.longitude], 17, { duration: 0.6 });
        if (draft && draft.marker) { draft.marker.setLatLng([p.coords.latitude, p.coords.longitude]); draft.lat = p.coords.latitude; draft.lon = p.coords.longitude; showCoords(); }
        else placeDraft(p.coords.latitude, p.coords.longitude);
      }, function () { showMsg("Could not get your location. Tap the map instead."); }, { enableHighAccuracy: true, timeout: 10000 });
    });
  }

  api("/api/meta").then(function (m) { meta = m; }).catch(function () {}).then(function () {
    buildCats(); initMap(); wire(); load();
  });
})();

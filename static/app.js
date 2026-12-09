(function () {
  "use strict";

  var PIN = { pothole: "#b91c1c", water: "#0369a1", garbage: "#4d7c0f", streetlight: "#b45309", drain: "#6d28d9", other: "#475569" };
  var TINT = { pothole: "#fee2e2", water: "#e0f2fe", garbage: "#ecfccb", streetlight: "#fef3c7", drain: "#ede9fe", other: "#e2e8f0" };
  var $ = function (id) { return document.getElementById(id); };
  var root = document.documentElement;

  // ---------- language ----------
  var LANG = "en";
  try { LANG = localStorage.getItem("lang") || ""; } catch (e) {}
  if (LANG !== "en" && LANG !== "hi") LANG = (navigator.language || "").toLowerCase().indexOf("hi") === 0 ? "hi" : "en";
  function t(key, vars) {
    var s = (I18N[LANG] && I18N[LANG][key]) || I18N.en[key] || key;
    if (vars) Object.keys(vars).forEach(function (k) { s = s.replace("{" + k + "}", vars[k]); });
    return s;
  }
  function areaName(k) { var a = meta.areas && meta.areas[k]; return a ? (a[LANG] || a.en) : ""; }
  function catName(k) { return (I18N[LANG].cats && I18N[LANG].cats[k]) || meta.categories[k] || k; }
  // translate a message that came from the server
  function tm(msg) {
    if (LANG === "en" || !msg) return msg;
    var m = /already within about (\d+) m/.exec(msg);
    if (m) return "इस जगह के लगभग " + m[1] + " मीटर के अंदर इसी तरह की रिपोर्ट पहले से है।";
    for (var i = 0; i < I18N.serverHi.length; i++) if (msg.indexOf(I18N.serverHi[i][0]) === 0) return I18N.serverHi[i][1];
    return msg;
  }
  function applyStatic() {
    root.lang = LANG;
    document.title = LANG === "hi" ? "रांची सिविक मैप | अपने इलाके की समस्याएँ दर्ज करें" : "Ranchi Civic Map | Report problems in your area";
    document.querySelectorAll("[data-i18n]").forEach(function (n) { n.textContent = t(n.getAttribute("data-i18n")); });
    document.querySelectorAll("[data-i18n-ph]").forEach(function (n) { n.placeholder = t(n.getAttribute("data-i18n-ph")); });
    document.querySelectorAll("[data-i18n-label]").forEach(function (n) { n.setAttribute("aria-label", t(n.getAttribute("data-i18n-label"))); });
    $("lang-toggle").textContent = LANG === "en" ? "हिन्दी" : "English";
    $("lang-toggle").setAttribute("aria-label", LANG === "en" ? "Switch to Hindi" : "Switch to English");
    if (window.refreshThemeLabel) window.refreshThemeLabel();
  }

  var meta = { categories: {}, areas: {}, center: [23.3441, 85.3096], bbox: [23.2, 85.2, 23.5, 85.45] };
  var issues = [], markers = {}, stats = null;
  var draft = null, picking = false, chosen = "", photoData = null;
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
    var n = $("toast");
    n.textContent = msg; n.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { n.classList.remove("show"); }, 2600);
  }
  function ago(iso) {
    var s = (Date.now() - new Date(iso).getTime()) / 1000;
    if (!isFinite(s) || s < 60) return t("justNow");
    if (s < 3600) return t("min", { n: Math.floor(s / 60) });
    if (s < 86400) return t("hour", { n: Math.floor(s / 3600) });
    var d = Math.floor(s / 86400);
    return t(d === 1 ? "day" : "days", { n: d });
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
      html: '<div class="pin ' + (i.status === "resolved" ? "resolved" : "") + '" style="background:' + (PIN[i.category] || "#475569") + '"></div>' });
  }
  function initMap() {
    map = L.map("map", { zoomControl: true, scrollWheelZoom: true, tap: false }).setView(meta.center, 13);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "&copy; OpenStreetMap contributors" }).addTo(map);
    layer = (L.markerClusterGroup ? L.markerClusterGroup({ showCoverageOnHover: false, maxClusterRadius: 45 }) : L.layerGroup()).addTo(map);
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
    var c = $("f-category").value, s = $("f-status").value, a = $("f-area").value;
    return issues.filter(function (i) { return (!c || i.category === c) && (!s || i.status === s) && (!a || i.area === a); });
  }
  function shareUrl(id) { return location.origin + location.pathname + "#issue-" + id; }
  function share(i) {
    var url = shareUrl(i.id);
    if (navigator.share) { navigator.share({ title: i.title, url: url }).catch(function () {}); return; }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(url).then(function () { toast(t("linkCopied")); }, function () { toast(url); });
    else toast(url);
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

      if (i.has_photo) {
        var a = el("a", "thumb"); a.href = "/api/issues/" + i.id + "/photo"; a.target = "_blank"; a.rel = "noopener";
        var img = el("img"); img.src = "/api/issues/" + i.id + "/photo"; img.alt = t("photoAlt"); img.loading = "lazy";
        img.onerror = function () { a.remove(); };
        a.appendChild(img); li.appendChild(a);
      }

      if (i.response) {
        var rb = el("div", "response");
        rb.appendChild(el("strong", "", t("response")));
        rb.appendChild(el("p", "", i.response.text));
        li.appendChild(rb);
      }
      var m1 = el("div", "meta");
      var tag = el("span", "tag", catName(i.category)); tag.style.background = TINT[i.category] || "#e2e8f0";
      var st = el("span", "tag", t(i.status));
      st.style.background = i.status === "resolved" ? "#dcfce7" : i.status === "in_progress" ? "#fef3c7" : "#ffffff";
      m1.append(tag, st);
      if (areaName(i.area)) m1.appendChild(el("span", "", areaName(i.area)));
      m1.appendChild(el("span", "", ago(i.created_at)));
      li.appendChild(m1);

      var row = el("div", "row");
      var vote = el("button", "btn", (i.voted ? t("backed") : t("back")) + " · " + i.upvotes);
      vote.type = "button"; vote.disabled = i.voted || i.status === "resolved";
      vote.setAttribute("aria-label", t(i.voted ? "votedLabel" : "voteLabel", { n: i.upvotes }));
      vote.addEventListener("click", function () { upvote(i.id); });
      var show = el("button", "btn", t("showMap")); show.type = "button";
      show.addEventListener("click", function () { focusIssue(i.id); });
      var sh = el("button", "btn", t("share")); sh.type = "button";
      sh.addEventListener("click", function () { share(i); });
      row.append(vote, show, sh);
      if (i.status === "resolved") {
        var nf = el("button", "btn", t("notFixed")); nf.type = "button"; nf.disabled = !!i.not_fixed_by_me;
        nf.addEventListener("click", function () { notFixed(i.id); });
        row.appendChild(nf);
      }
      li.appendChild(row);
      if (i.status === "resolved" && i.not_fixed > 0) li.appendChild(el("p", "meta warn", t("notFixedCount", { n: i.not_fixed })));
      list.appendChild(li);
    });
    layer.clearLayers();
    rows.forEach(function (i) { if (markers[i.id]) markers[i.id].addTo(layer); });
  }
  function renderStats() {
    var box = $("stats"); box.textContent = "";
    if (!stats) return;
    [["total", stats.total], ["open", stats.by_status.open], ["in_progress", stats.by_status.in_progress], ["resolved", stats.by_status.resolved]]
      .forEach(function (x) { box.appendChild(el("span", "stat s-" + x[0], t(x[0]) + " " + (x[1] || 0))); });
  }
  function buildFilters() {
    var c = $("f-category"), s = $("f-status"), ar = $("f-area"), cv = c.value, sv = s.value, av = ar.value;
    c.textContent = ""; s.textContent = ""; ar.textContent = "";
    var o = el("option", "", t("allTypes")); o.value = ""; c.appendChild(o);
    Object.keys(meta.categories).forEach(function (k) { var x = el("option", "", catName(k)); x.value = k; c.appendChild(x); });
    var a = el("option", "", t("all")); a.value = ""; s.appendChild(a);
    ["open", "in_progress", "resolved"].forEach(function (k) { var x = el("option", "", t(k)); x.value = k; s.appendChild(x); });
    var o2 = el("option", "", t("allAreas")); o2.value = ""; ar.appendChild(o2);
    var present = {};
    issues.forEach(function (i) { present[i.area] = true; });
    Object.keys(meta.areas || {}).filter(function (k) { return present[k] || k === av; })
      .sort(function (x, y) { return (x === "other") - (y === "other") || areaName(x).localeCompare(areaName(y), LANG); })
      .forEach(function (k) { var x = el("option", "", areaName(k)); x.value = k; ar.appendChild(x); });
    c.value = cv; s.value = sv; ar.value = av;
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
    card.classList.add("flash");
    setTimeout(function () { card.classList.remove("flash"); }, 1400);
  }
  function openFromHash() {
    var m = /^#issue-(\d+)$/.exec(location.hash);
    if (!m) return;
    var id = parseInt(m[1], 10);
    if (!issues.some(function (x) { return x.id === id; })) { toast(t("generic")); return; }
    $("f-category").value = ""; $("f-status").value = ""; $("f-area").value = ""; render();
    focusIssue(id); setTimeout(function () { highlight(id); }, 700);
  }

  // ---------- data ----------
  function load() {
    return Promise.all([api("/api/issues"), api("/api/stats")]).then(function (r) {
      issues = r[0]; stats = r[1]; buildFilters(); drawMarkers(); render(); renderStats();
      if (heatOn) loadHeat();
    }).catch(function () { toast(t("loadFail")); });
  }
  function upvote(id) {
    api("/api/issues/" + id + "/upvote", { method: "POST" })
      .then(function () { toast(t("voted")); return load(); })
      .catch(function (e) { toast(tm(e.message)); load(); });
  }
  function notFixed(id) {
    api("/api/issues/" + id + "/not-fixed", { method: "POST" })
      .then(function (r) { toast(r.reopened ? t("reopened") : t("notFixedDone", { n: r.count, m: r.needed })); return load(); })
      .catch(function (e) { toast(tm(e.message)); load(); });
  }

  // ---------- place search (OpenStreetMap Nominatim; one request at a time, at most one a second) ----------
  var lastSearch = 0;
  function closeResults() { var r = $("results"); r.hidden = true; r.textContent = ""; }
  function searchPlace(q) {
    var now = Date.now();
    if (now - lastSearch < 1100) return;
    lastSearch = now;
    var b = meta.bbox;  // south, west, north, east
    var params = new URLSearchParams({ q: q + ", Ranchi", format: "jsonv2", limit: "6", bounded: "1", countrycodes: "in",
      viewbox: [b[1], b[2], b[3], b[0]].join(","), "accept-language": LANG });
    $("search-btn").disabled = true;
    fetch("https://nominatim.openstreetmap.org/search?" + params.toString())
      .then(function (r) { if (!r.ok) throw new Error("search"); return r.json(); })
      .then(function (list) {
        var ul = $("results"); ul.textContent = "";
        if (!list.length) { toast(t("noPlace")); ul.hidden = true; return; }
        list.forEach(function (p) {
          var li = el("li"), btn = el("button", "", p.display_name.split(",").slice(0, 3).join(","));
          btn.type = "button";
          btn.addEventListener("click", function () { map.flyTo([parseFloat(p.lat), parseFloat(p.lon)], 17, { duration: 0.7 }); closeResults(); });
          li.appendChild(btn); ul.appendChild(li);
        });
        ul.hidden = false;
      })
      .catch(function () { toast(t("searchFail")); })
      .then(function () { $("search-btn").disabled = false; });
  }

  function loadHeat() {
    api("/api/heat").then(function (cells) {
      if (heatLayer) map.removeLayer(heatLayer);
      var max = Math.max.apply(null, cells.map(function (c) { return c.count; }).concat(1));
      heatLayer = L.heatLayer(cells.map(function (c) { return [c.lat, c.lon, c.count / max]; }), { radius: 30, blur: 22, maxZoom: 16 });
      if (heatOn) heatLayer.addTo(map);
    });
  }

  // ---------- photo ----------
  function compress(file) {
    return new Promise(function (resolve, reject) {
      var url = URL.createObjectURL(file), img = new Image();
      img.onload = function () {
        var s = Math.min(1, 1024 / Math.max(img.width, img.height));
        var c = document.createElement("canvas");
        c.width = Math.max(1, Math.round(img.width * s)); c.height = Math.max(1, Math.round(img.height * s));
        c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(url);
        var q = 0.8, d = c.toDataURL("image/jpeg", q);
        while (d.length > 480000 && q > 0.35) { q -= 0.15; d = c.toDataURL("image/jpeg", q); }
        resolve(d);
      };
      img.onerror = function () { URL.revokeObjectURL(url); reject(new Error("photo")); };
      img.src = url;
    });
  }
  function clearPhoto() { photoData = null; $("photo").value = ""; $("photo-preview").hidden = true; $("photo-img").removeAttribute("src"); }

  // ---------- reporting ----------
  function setPicking(on) { picking = on; document.body.classList.toggle("picking", on); $("banner").hidden = !on; }
  function placeDraft(lat, lon) {
    if (draft && draft.marker) map.removeLayer(draft.marker);
    var m = L.marker([lat, lon], { draggable: true, icon: L.divIcon({ className: "", iconSize: [20, 20], iconAnchor: [10, 10], html: '<div class="pin draft"></div>' }) }).addTo(map);
    m.on("dragend", function () { var p = m.getLatLng(); draft.lat = p.lat; draft.lon = p.lng; showCoords(); });
    draft = { lat: lat, lon: lon, marker: m };
    setPicking(false);
    openForm();
  }
  function showCoords() { if (draft) $("coords").textContent = t("pin", { lat: draft.lat.toFixed(5), lon: draft.lon.toFixed(5) }); }
  function openForm() { showCoords(); clearMsg(); $("form").hidden = false; $("title").focus({ preventScroll: true }); }
  function closeForm(keepText) {
    $("form").hidden = true; setPicking(false);
    if (draft && draft.marker) map.removeLayer(draft.marker);
    draft = null;
    if (!keepText) { $("title").value = ""; $("desc").value = ""; chosen = ""; paintCats(); clearPhoto(); }
  }
  function clearMsg() { $("msg").hidden = true; $("dup").hidden = true; }
  function showMsg(text) { var m = $("msg"); m.textContent = text; m.hidden = false; }
  function paintCats() { document.querySelectorAll("#cats .chip").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.key === chosen)); }); }
  function buildCats() {
    var box = $("cats"); box.textContent = "";
    Object.keys(meta.categories).forEach(function (k) {
      var b = el("button", "chip", catName(k));
      b.type = "button"; b.dataset.key = k; b.setAttribute("aria-pressed", "false");
      b.addEventListener("click", function () { chosen = k; paintCats(); });
      box.appendChild(b);
    });
    paintCats();
  }
  function submit(force) {
    if (!draft) { showMsg(t("tapMap")); return; }
    clearMsg();
    var btn = $("send"); btn.disabled = true;
    api("/api/issues", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ category: chosen, title: $("title").value, description: $("desc").value, lat: draft.lat, lon: draft.lon, force: !!force, photo: photoData })
    }).then(function (created) {
      closeForm(false); toast(t("sent"));
      return load().then(function () { focusIssue(created.id); });
    }).catch(function (e) {
      if (e.status === 409 && e.data && e.data.duplicate) {
        showMsg(tm(e.message) + " " + t("dupName", { title: e.data.duplicate.title }));
        $("dup").hidden = false;
        $("dup-vote").onclick = function () { var id = e.data.duplicate.id; closeForm(false); upvote(id); };
      } else { showMsg(tm(e.message)); }
    }).then(function () { btn.disabled = false; });
  }

  // ---------- wiring ----------
  function refreshLanguage() {
    applyStatic(); buildFilters(); buildCats();
    if (draft) showCoords();
    if (issues.length || stats) { render(); renderStats(); }
  }
  function wire() {
    $("report-btn").addEventListener("click", function () {
      if (!$("form").hidden) return;
      setPicking(true);
      $("map").scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
    $("lang-toggle").addEventListener("click", function () {
      LANG = LANG === "en" ? "hi" : "en";
      try { localStorage.setItem("lang", LANG); } catch (e) {}
      refreshLanguage();
    });
    $("search").addEventListener("submit", function (e) {
      e.preventDefault();
      var q = $("q").value.trim();
      if (q.length >= 2) searchPlace(q); else closeResults();
    });
    $("q").addEventListener("input", function () { if (!this.value) closeResults(); });
    $("banner-cancel").addEventListener("click", function () { setPicking(false); });
    $("cancel").addEventListener("click", function () { closeForm(false); });
    $("form").addEventListener("submit", function (e) { e.preventDefault(); submit(false); });
    $("dup-force").addEventListener("click", function () { submit(true); });
    $("f-category").addEventListener("change", render);
    $("f-status").addEventListener("change", render);
    $("f-area").addEventListener("change", render);
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") { if (!$("results").hidden) closeResults(); else if (!$("form").hidden) closeForm(true); else setPicking(false); } });
    window.addEventListener("hashchange", openFromHash);

    $("photo").addEventListener("change", function () {
      var f = this.files && this.files[0];
      if (!f) return;
      compress(f).then(function (dataUrl) {
        photoData = dataUrl.split(",")[1];
        $("photo-img").src = dataUrl; $("photo-preview").hidden = false;
      }).catch(function () { clearPhoto(); showMsg(t("photoFail")); });
    });
    $("photo-remove").addEventListener("click", clearPhoto);

    $("heat-toggle").addEventListener("click", function () {
      heatOn = !heatOn;
      this.setAttribute("aria-pressed", String(heatOn));
      if (heatOn) loadHeat(); else if (heatLayer) map.removeLayer(heatLayer);
    });
    $("locate").addEventListener("click", function () {
      if (!navigator.geolocation) { showMsg(t("noGeo")); return; }
      navigator.geolocation.getCurrentPosition(function (p) {
        map.flyTo([p.coords.latitude, p.coords.longitude], 17, { duration: 0.6 });
        if (draft && draft.marker) { draft.marker.setLatLng([p.coords.latitude, p.coords.longitude]); draft.lat = p.coords.latitude; draft.lon = p.coords.longitude; showCoords(); }
        else placeDraft(p.coords.latitude, p.coords.longitude);
      }, function () { showMsg(t("geoFail")); }, { enableHighAccuracy: true, timeout: 10000 });
    });
  }

  if ("serviceWorker" in navigator) window.addEventListener("load", function () { navigator.serviceWorker.register("/sw.js").catch(function () {}); });
  api("/api/meta").then(function (m) { meta = m; }).catch(function () {}).then(function () {
    applyStatic(); buildFilters(); buildCats(); initMap(); wire();
    load().then(openFromHash);
  });
})();

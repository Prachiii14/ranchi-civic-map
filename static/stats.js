(function () {
  "use strict";
  var PIN = { pothole: "#b91c1c", water: "#0369a1", garbage: "#4d7c0f", streetlight: "#b45309", drain: "#6d28d9", other: "#475569" };
  var root = document.documentElement, $ = function (id) { return document.getElementById(id); };
  var LANG = "en";
  try { LANG = localStorage.getItem("lang") || ""; } catch (e) {}
  if (LANG !== "en" && LANG !== "hi") LANG = (navigator.language || "").toLowerCase().indexOf("hi") === 0 ? "hi" : "en";
  var data = null, meta = { categories: {}, areas: {} };

  function t(k, v) { var s = (I18N[LANG] && I18N[LANG][k]) || I18N.en[k] || k; if (v) Object.keys(v).forEach(function (x) { s = s.replace("{" + x + "}", v[x]); }); return s; }
  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; }
  function catName(k) { return (I18N[LANG].cats && I18N[LANG].cats[k]) || meta.categories[k] || k; }
  function areaName(k) { var a = meta.areas[k]; return a ? (a[LANG] || a.en) : k; }
  function num(n) { return n === null || n === undefined ? "–" : String(n); }

  function bars(box, rows, color, max) {
    box.textContent = "";
    if (!rows.length || !max) { box.appendChild(el("p", "note-line", t("noData"))); return; }
    rows.forEach(function (r) {
      var row = el("div", "bar-row");
      row.setAttribute("role", "img"); row.setAttribute("aria-label", r.label + ": " + r.value);
      var track = el("div", "track"), fill = el("div", "fill");
      fill.style.width = Math.max(0, (r.value / max) * 100) + "%"; fill.style.background = r.color || color;
      track.appendChild(fill);
      row.append(el("span", "", r.label), track, el("span", "val", String(r.value)));
      box.appendChild(row);
    });
  }

  function draw() {
    document.documentElement.lang = LANG;
    document.querySelectorAll("[data-i18n]").forEach(function (n) { n.textContent = t(n.getAttribute("data-i18n")); });
    $("lang-toggle").textContent = LANG === "en" ? "हिन्दी" : "English";
    if (window.refreshThemeLabel) window.refreshThemeLabel();
    if (!data) return;

    var k = $("kpis"); k.textContent = "";
    [[data.total, t("kpiTotal")],
     [data.resolved_share === null ? "–" : data.resolved_share + "%", t("kpiResolved")],
     [data.resolution.median_days === null ? "–" : data.resolution.median_days + " " + t("daysUnit"), t("kpiMedian")],
     [data.open_median_age_days === null ? "–" : data.open_median_age_days + " " + t("daysUnit"), t("kpiOpenAge")]]
      .forEach(function (x) { var d = el("div", "kpi"); d.append(el("b", "", String(x[0])), el("span", "", x[1])); k.appendChild(d); });

    var cats = Object.keys(data.by_category).map(function (c) { return { label: catName(c), value: data.by_category[c], color: PIN[c] }; })
      .sort(function (a, b) { return b.value - a.value; });
    bars($("c-cat"), cats, "#1f4e79", Math.max.apply(null, cats.map(function (c) { return c.value; }).concat(0)));

    var areas = data.by_area.slice(0, 10).map(function (a) { return { label: areaName(a.area), value: a.count }; });
    bars($("c-area"), areas, "#1f4e79", areas.length ? areas[0].value : 0);

    var wk = $("c-week"); wk.textContent = "";
    var wmax = Math.max.apply(null, data.weekly.map(function (w) { return w.count; }).concat(0));
    if (!wmax) wk.appendChild(el("p", "note-line", t("noData")));
    else {
      var wrap = el("div", "weeks");
      data.weekly.forEach(function (w) {
        var c = el("div", "week"), col = el("div", "col");
        col.style.height = (w.count / wmax) * 100 + "%";
        var d = new Date(w.week_start + "T00:00:00");
        c.append(el("b", "", String(w.count)), col, el("span", "", d.toLocaleDateString(LANG === "hi" ? "hi-IN" : "en-IN", { day: "numeric", month: "short" })));
        c.setAttribute("role", "img"); c.setAttribute("aria-label", w.week_start + ": " + w.count);
        wrap.appendChild(c);
      });
      wk.appendChild(wrap);
    }

    var res = Object.keys(data.resolution.by_category).filter(function (c) { return data.resolution.by_category[c] !== null; })
      .map(function (c) { return { label: catName(c), value: data.resolution.by_category[c], color: PIN[c] }; })
      .sort(function (a, b) { return b.value - a.value; });
    var box = $("c-res");
    if (!res.length) { box.textContent = ""; box.appendChild(el("p", "note-line", t("noResolution"))); }
    else bars(box, res, "#1f4e79", Math.max.apply(null, res.map(function (r) { return r.value; })));
  }

  document.addEventListener("DOMContentLoaded", function () {
    $("lang-toggle").addEventListener("click", function () {
      LANG = LANG === "en" ? "hi" : "en";
      try { localStorage.setItem("lang", LANG); } catch (e) {}
      draw();
    });
    draw();
    Promise.all([fetch("/api/meta").then(function (r) { return r.json(); }), fetch("/api/stats/detail").then(function (r) { return r.json(); })])
      .then(function (r) { meta = r[0]; data = r[1]; draw(); })
      .catch(function () { $("kpis").textContent = ""; $("kpis").appendChild(el("p", "note-line", t("noData"))); });
  });
})();

// Light/dark theme. Used by the map page and the admin page.
(function () {
  var root = document.documentElement;
  function get() { try { return localStorage.getItem("theme"); } catch (e) { return null; } }
  function set(v) { try { localStorage.setItem("theme", v); } catch (e) {} }
  var start = get();
  if (start !== "dark" && start !== "light") start = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  root.setAttribute("data-theme", start);

  window.refreshThemeLabel = function () {
    var b = document.getElementById("theme-toggle");
    if (!b) return;
    var dark = root.getAttribute("data-theme") === "dark", hi = root.lang === "hi";
    b.textContent = dark ? (hi ? "लाइट" : "Light") : (hi ? "डार्क" : "Dark");
  };
  document.addEventListener("DOMContentLoaded", function () {
    var b = document.getElementById("theme-toggle");
    if (!b) return;
    window.refreshThemeLabel();
    b.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next); set(next); window.refreshThemeLabel();
    });
  });
})();

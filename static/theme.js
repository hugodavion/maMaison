/* Synchronous FOUC-free color-scheme bootstrap (external file to satisfy strict CSP). */
(function () {
  function applyScheme(value) {
    var scheme = value === "light" || value === "dark" ? value : "light dark";
    var meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.content = scheme;
    var themeMeta = document.querySelector('meta[name="theme-color"]');
    if (themeMeta) {
      var isDark = scheme === "dark" || (scheme === "light dark" && window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches);
      themeMeta.content = isDark ? "#111822" : "#d7e1ec";
    }
  }
  try {
    applyScheme(localStorage.getItem("color-scheme"));
  } catch (_err) {
    applyScheme("light dark");
  }
  window.addEventListener("storage", function (event) {
    if (event.key === "color-scheme") applyScheme(event.newValue);
  });
  if (window.matchMedia) {
    var mq = window.matchMedia("(prefers-color-scheme: dark)");
    if (mq.addEventListener) {
      mq.addEventListener("change", function () {
        try {
          applyScheme(localStorage.getItem("color-scheme"));
        } catch (_err) {
          applyScheme("light dark");
        }
      });
    }
  }
  window.__applyColorScheme = applyScheme;
})();

/* Botones «Compartir» de las notas de InfoDataGGM.
   Arma los enlaces de X, WhatsApp, Facebook y Mail en el navegador,
   a partir de la URL canónica (o og:url / location.href) y el título de la nota. */
(function () {
  "use strict";

  function meta(selector) {
    var el = document.querySelector(selector);
    return el ? (el.getAttribute("content") || "").trim() : "";
  }

  function urlNota() {
    var canon = document.querySelector('link[rel="canonical"]');
    if (canon && canon.href) return canon.href;
    var og = meta('meta[property="og:url"]');
    if (og) return og;
    return location.href.split("#")[0].split("?")[0];
  }

  function tituloNota() {
    var og = meta('meta[property="og:title"]');
    if (og) return og;
    var h1 = document.querySelector("h1.nota-title, h1");
    if (h1 && h1.textContent.trim()) return h1.textContent.trim();
    return document.title.replace(/\s*·\s*InfoDataGGM\s*$/, "").trim();
  }

  function destino(red, titulo, url) {
    var t = encodeURIComponent(titulo);
    var u = encodeURIComponent(url);
    switch (red) {
      case "x": return "https://x.com/intent/post?text=" + t + "&url=" + u + "&via=infodataggm";
      case "whatsapp": return "https://wa.me/?text=" + encodeURIComponent(titulo + " " + url);
      case "facebook": return "https://www.facebook.com/sharer/sharer.php?u=" + u;
      case "mail": return "mailto:?subject=" + t + "&body=" + u;
    }
    return null;
  }

  function redDe(btn) {
    var d = (btn.getAttribute("data-share") || btn.textContent || "").trim().toLowerCase();
    if (d === "x" || d === "twitter") return "x";
    if (d.indexOf("whatsapp") === 0) return "whatsapp";
    if (d.indexOf("facebook") === 0) return "facebook";
    if (d.indexOf("mail") === 0 || d.indexOf("correo") === 0) return "mail";
    return null;
  }

  function iniciar() {
    var filas = document.querySelectorAll(".share-row");
    if (!filas.length) return;
    var url = urlNota();
    var titulo = tituloNota();

    Array.prototype.forEach.call(filas, function (fila) {
      fila.setAttribute("aria-label", "Compartir");
      var botones = fila.querySelectorAll(".share-btn");
      Array.prototype.forEach.call(botones, function (btn) {
        var red = redDe(btn);
        var href = red && destino(red, titulo, url);
        if (!href) return;
        btn.removeAttribute("aria-disabled");
        btn.setAttribute("title", "Compartir por " + btn.textContent.trim());
        btn.addEventListener("click", function (ev) {
          ev.preventDefault();
          if (red === "mail") {
            window.location.href = href;
            return;
          }
          var w = window.open(href, "_blank", "noopener,noreferrer");
          if (w) { try { w.opener = null; } catch (e) {} }
          else { window.location.href = href; }
        });
      });
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", iniciar);
  } else {
    iniciar();
  }
})();

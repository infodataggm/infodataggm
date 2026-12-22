/* Botones «Compartir» de las notas de InfoDataGGM.
   Arma los enlaces de X, WhatsApp, Facebook y Mail en el navegador,
   a partir de la URL canónica (o og:url / location.href) y el título de la nota.
   Además agrega al pie de cada nota la invitación a seguir el canal de WhatsApp. */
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


  /* Invitación discreta a seguir el canal de WhatsApp, al pie de cada nota. */
  var CANAL_WHATSAPP = "https://whatsapp.com/channel/0029Vb9uY625Ui2buw88c13m";

  function agregarCanalWhatsApp() {
    if (document.querySelector(".canal-whatsapp")) return;
    var articulo = document.querySelector("main.nota-wrap article") || document.querySelector("article");
    if (!articulo) return;

    var caja = document.createElement("p");
    caja.className = "canal-whatsapp";
    caja.style.cssText = "margin:26px 0 4px;padding-top:16px;border-top:1px solid #dfe6eb;max-width:42em;";

    var enlace = document.createElement("a");
    enlace.href = CANAL_WHATSAPP;
    enlace.target = "_blank";
    enlace.rel = "noopener";
    enlace.textContent = "Seguí el canal de WhatsApp de InfoDataGGM · GGM Data";
    enlace.style.cssText = "display:inline-flex;align-items:center;gap:8px;max-width:100%;box-sizing:border-box;" +
      "border:1px solid #dfe6eb;background:#fff;color:#061827;font-size:13px;font-weight:600;line-height:1.4;" +
      "padding:10px 14px;text-decoration:none;";

    var icono = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    icono.setAttribute("viewBox", "0 0 24 24");
    icono.setAttribute("width", "16");
    icono.setAttribute("height", "16");
    icono.setAttribute("aria-hidden", "true");
    icono.setAttribute("focusable", "false");
    icono.style.cssText = "flex:0 0 auto;fill:#007e6b;";
    var trazo = document.createElementNS("http://www.w3.org/2000/svg", "path");
    trazo.setAttribute("d", "M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm0 18.2a8.2 8.2 0 0 1-4.2-1.2l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8-.2-.1-.4-.1-.6.1l-.8 1c-.1.2-.3.2-.5.1a6.7 6.7 0 0 1-3.4-3c-.3-.4.3-.4.7-1.3.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5c-.2 0-.4.1-.7.3-.2.3-.9.9-.9 2.1s.9 2.4 1 2.6c.1.2 1.8 2.8 4.4 3.9 1.6.7 2.3.8 3.1.6.5-.1 1.5-.6 1.7-1.2.2-.6.2-1.1.2-1.2-.1-.1-.3-.2-.6-.3z");
    icono.appendChild(trazo);

    enlace.insertBefore(icono, enlace.firstChild);
    caja.appendChild(enlace);
    articulo.appendChild(caja);
  }

  function arrancar() {
    iniciar();
    agregarCanalWhatsApp();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", arrancar);
  } else {
    arrancar();
  }
})();

(function () {
  "use strict";

  var TZ = "America/Argentina/Cordoba";

  function fechaLarga(date) {
    var fmt = new Intl.DateTimeFormat("es-AR", {
      weekday: "long",
      day: "numeric",
      month: "long",
      year: "numeric",
      timeZone: TZ,
    });
    var s = fmt.format(date || new Date()).replace(/,/g, "");
    return s.charAt(0).toUpperCase() + s.slice(1);
  }

  function aplicarFecha() {
    var larga = fechaLarga(new Date());
    var topbar = document.getElementById("fecha-hoy") || document.querySelector(".topbar-date");
    if (topbar) topbar.textContent = larga + " · Córdoba, Argentina";
    var edicion = document.getElementById("edicion-fecha") || document.querySelector(".footer-legal span:last-child");
    if (edicion) edicion.textContent = "Edición del " + larga.toLowerCase();
    if (document.title && /Edición del/i.test(document.title)) {
      document.title = document.title.replace(/Edición del .+$/i, "Edición del " + larga.toLowerCase());
    }
  }

  function basePath() {
    var scripts = document.getElementsByTagName("script");
    var i, src;
    for (i = scripts.length - 1; i >= 0; i--) {
      src = scripts[i].getAttribute("src") || "";
      if (src.indexOf("sitio.js") !== -1) {
        return src.replace(/js\/sitio\.js(?:\?.*)?$/, "");
      }
    }
    if (/\/notas\//.test(location.pathname)) return "../";
    return "";
  }

  function renderTicker(data, base) {
    var root = document.getElementById("cinta-indicadores") || document.querySelector(".ticker");
    if (!root || !data || !data.items || !data.items.length) return;
    var flag = root.querySelector(".ticker-flag");
    var html = flag ? flag.outerHTML : '<span class="ticker-flag">Indicadores</span>';
    data.items.forEach(function (it) {
      var label = (it.label || "") + " (" + (it.fecha_corta || "") + ") ";
      var valor = it.valor || "";
      var title = "Fuente: " + (it.fuente || "") + ". Dato al " + (it.fecha || it.fecha_corta || "") + ".";
      var inner = escapeHtml(label) + "<strong>" + escapeHtml(valor) + "</strong>";
      if (it.href) {
        html +=
          '<a class="tick" href="' +
          escapeAttr(base + it.href) +
          '" title="' +
          escapeAttr(title) +
          '">' +
          inner +
          "</a>";
      } else {
        html += '<span class="tick" title="' + escapeAttr(title) + '">' + inner + "</span>";
      }
    });
    root.innerHTML = html;
  }

  function escapeHtml(s) {
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function escapeAttr(s) {
    return escapeHtml(s).replace(/"/g, "&quot;");
  }

  var ORDEN = [
    "dolar_oficial",
    "dolar_mayorista",
    "dolar_blue",
    "riesgo_pais",
    "reservas",
    "tasa_tamar",
    "inflacion",
  ];

  function mergeItems(baseItems, apiItems) {
    var map = {};
    (baseItems || []).forEach(function (it) {
      if (it && it.id) map[it.id] = it;
    });
    (apiItems || []).forEach(function (it) {
      if (it && it.id) map[it.id] = it;
    });
    return ORDEN.map(function (id) {
      return map[id];
    }).filter(Boolean);
  }

  function cargarIndicadores() {
    var base = basePath();
    var jsonItems = [];
    return fetch(base + "data/indicadores.json", { cache: "no-store" })
      .then(function (res) {
        if (!res.ok) throw new Error("HTTP " + res.status);
        return res.json();
      })
      .then(function (data) {
        jsonItems = (data && data.items) || [];
        if (jsonItems.length) renderTicker({ items: jsonItems }, base);
      })
      .catch(function () {})
      .then(function () {
        return cargarApis(base, jsonItems);
      });
  }

  function bcraUltimo(idVariable) {
    return fetch(
      "https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/" + idVariable + "?limit=1",
      { cache: "no-store" }
    )
      .then(function (res) {
        if (!res.ok) throw new Error("BCRA " + idVariable);
        return res.json();
      })
      .then(function (data) {
        var det = (((data.results || [])[0] || {}).detalle) || [];
        if (!det.length) throw new Error("BCRA vacío " + idVariable);
        var fila = det.reduce(function (a, b) {
          return (a.fecha || "") > (b.fecha || "") ? a : b;
        });
        return { fecha: fila.fecha.slice(0, 10), valor: Number(fila.valor) };
      });
  }

  function fechaCorta(iso) {
    var p = iso.split("-");
    return p[2] + "/" + p[1];
  }

  function arMiles(n) {
    return Math.round(n)
      .toString()
      .replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  }

  function arDec(n, decimals) {
    var f = Number(n).toFixed(decimals).split(".");
    var entero = f[0].replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    return decimals ? entero + "," + f[1] : entero;
  }

  function mesCorto(iso) {
    var meses = ["ene.", "feb.", "mar.", "abr.", "may.", "jun.", "jul.", "ago.", "sept.", "oct.", "nov.", "dic."];
    var p = iso.split("-");
    return meses[Number(p[1]) - 1] + " " + p[0];
  }

  function isoDesdeUtc(ts) {
    var d = new Date(ts);
    var fmt = new Intl.DateTimeFormat("en-CA", {
      timeZone: TZ,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    });
    return fmt.format(d);
  }

  function cargarApis(base, jsonItems) {
    var items = [];
    function push(id, label, valor, fecha, fechaCortaTxt, fuente, href) {
      items.push({
        id: id,
        label: label,
        valor: valor,
        fecha: fecha,
        fecha_corta: fechaCortaTxt,
        fuente: fuente,
        href: href || null,
      });
    }

    var pOficial = bcraUltimo(4)
      .then(function (r) {
        push(
          "dolar_oficial",
          "Dólar oficial venta",
          "$" + arDec(r.valor, 0),
          r.fecha,
          fechaCorta(r.fecha),
          "BCRA, tipo de cambio minorista (promedio vendedor)",
          "notas/mercados-cierre-semanal-27-noviembre.html"
        );
      })
      .catch(function () {});

    var pMayor = bcraUltimo(5)
      .then(function (r) {
        push(
          "dolar_mayorista",
          "Dólar mayorista",
          "$" + arDec(r.valor, 2),
          r.fecha,
          fechaCorta(r.fecha),
          "BCRA, tipo de cambio mayorista de referencia (Com. A 3500)",
          "notas/mercados-cierre-semanal-27-noviembre.html"
        );
      })
      .catch(function () {});

    var pBlue = fetch("https://dolarapi.com/v1/dolares/blue", { cache: "no-store" })
      .then(function (res) {
        return res.json();
      })
      .then(function (d) {
        var fecha = isoDesdeUtc(d.fechaActualizacion || d.fecha);
        push(
          "dolar_blue",
          "Dólar blue venta",
          "$" + arDec(d.venta, 0),
          fecha,
          fechaCorta(fecha),
          "dolarapi.com",
          "notas/mercados-cierre-semanal-27-noviembre.html"
        );
      })
      .catch(function () {});

    var pRiesgo = fetch("https://api.argentinadatos.com/v1/finanzas/indices/riesgo-pais/ultimo", {
      cache: "no-store",
    })
      .then(function (res) {
        return res.json();
      })
      .then(function (d) {
        var fecha = (d.fecha || "").slice(0, 10);
        push(
          "riesgo_pais",
          "Riesgo país",
          arMiles(d.valor),
          fecha,
          fechaCorta(fecha),
          "ArgentinaDatos, índice EMBI Argentina (J.P. Morgan)",
          "notas/mercados-cierre-semanal-27-noviembre.html"
        );
      })
      .catch(function () {});

    var pRes = bcraUltimo(1)
      .then(function (r) {
        push(
          "reservas",
          "Reservas",
          "US$ " + arMiles(r.valor) + " M",
          r.fecha,
          fechaCorta(r.fecha),
          "BCRA, reservas internacionales (millones de dólares, cifras provisorias)"
        );
      })
      .catch(function () {});

    var pTamar = bcraUltimo(44)
      .then(function (r) {
        push(
          "tasa_tamar",
          "Tasa TAMAR",
          arDec(r.valor, 2) + "%",
          r.fecha,
          fechaCorta(r.fecha),
          "BCRA, tasa TAMAR de bancos privados (porcentaje nominal anual)"
        );
      })
      .catch(function () {});

    var pIpc = bcraUltimo(27)
      .then(function (r) {
        push(
          "inflacion",
          "Inflación",
          arDec(r.valor, 1) + "%",
          r.fecha,
          mesCorto(r.fecha),
          "INDEC, IPC nacional (serie republicada por el BCRA)",
          "notas/ipc-octubre-2026.html"
        );
      })
      .catch(function () {});

    return Promise.all([pOficial, pMayor, pBlue, pRiesgo, pRes, pTamar, pIpc]).then(function () {
      var merged = mergeItems(jsonItems, items);
      if (!merged.length) return;
      renderTicker({ items: merged }, base);
    });
  }

  aplicarFecha();
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", aplicarFecha);
  }
  cargarIndicadores();
})();

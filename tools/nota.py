# Genera notas internas con el diseño de las existentes (plantilla: notas/tregua-paso-congreso.html)
import re, html, os
from pathlib import Path
# Raíz del repo: por defecto, la carpeta que contiene tools/ (sirve en GitHub Actions y en cualquier clon).
REPO = os.environ.get("INFODATA_REPO") or str(Path(__file__).resolve().parents[1])
_tpl = open(REPO + "/notas/tregua-paso-congreso.html", encoding="utf-8").read()
HEAD = _tpl[:_tpl.index('<main class="wrap nota-wrap">')]
ASIDE = _tpl[_tpl.index('<aside class="nota-side">'):_tpl.index('</main>')]
FOOT = _tpl[_tpl.index('</main>'):]
NAV_IDS = ["ultimos-titulares","provincias","mundo","negocios","politica","economia","tecnologia","mercados","artes","vida-sana","salud","deportes"]
SECC_NOMBRE = {"provincias":"Provincias","mundo":"Mundo","negocios":"Negocios","politica":"Política","economia":"Economía","tecnologia":"Tecnología","mercados":"Mercados y finanzas","artes":"Artes","vida-sana":"Vida sana","salud":"Salud","deportes":"Deportes"}
e = lambda s: html.escape(s, quote=True)
BASE = "https://infodataggm.ar"

def _image_size(foto):
    path = os.path.join(REPO, "img", foto)
    try:
        data = open(path, "rb").read(65536)
    except OSError:
        return None, None
    if data[:2] == b"\xff\xd8":
        i = 2
        while i < len(data) - 9:
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                i += 2
                continue
            seglen = int.from_bytes(data[i + 2:i + 4], "big")
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF) and i + 9 <= len(data):
                h = int.from_bytes(data[i + 5:i + 7], "big")
                w = int.from_bytes(data[i + 7:i + 9], "big")
                return w, h
            i += 2 + seglen
        return None, None
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        import struct
        w, h = struct.unpack(">II", data[16:24])
        return w, h
    return None, None

def social_meta(title, desc, slug, foto):
    url = f"{BASE}/notas/{slug}.html"
    image = f"{BASE}/img/{foto}"
    w, h = _image_size(foto)
    lines = [
        '  <meta name="twitter:card" content="summary_large_image">',
        '  <meta name="twitter:site" content="@infodataggm">',
        f'  <meta name="twitter:title" content="{e(title)}">',
        f'  <meta name="twitter:description" content="{e(desc[:200])}">',
        f'  <meta name="twitter:image" content="{e(image)}">',
        '  <meta property="og:type" content="article">',
        f'  <meta property="og:url" content="{e(url)}">',
        f'  <meta property="og:title" content="{e(title)}">',
        f'  <meta property="og:description" content="{e(desc[:200])}">',
        f'  <meta property="og:image" content="{e(image)}">',
    ]
    if w and h:
        lines.append(f'  <meta property="og:image:width" content="{w}">')
        lines.append(f'  <meta property="og:image:height" content="{h}">')
    lines += [
        '  <meta property="og:site_name" content="InfoDataGGM">',
        '  <meta property="og:locale" content="es_AR">',
    ]
    return "\n".join(lines) + "\n"

def head(title, desc, seccion, slug, foto):
    h = re.sub(r"<title>.*?</title>", f"<title>{e(title)} · InfoDataGGM</title>", HEAD, flags=re.S)
    h = re.sub(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{e(desc[:200])}">', h)
    h = re.sub(r'(?:\n)?  <meta (?:name="twitter:|property="og:)[^>]*>', "", h)
    h = h.replace(
        '  <link rel="stylesheet"',
        social_meta(title, desc, slug, foto) + '  <link rel="stylesheet"',
        1,
    )
    h = h.replace(' class="is-active" aria-current="page"', '')
    h = h.replace(f'<a href="../index.html#{seccion}">', f'<a href="../index.html#{seccion}" class="is-active" aria-current="page">', 1)
    return h

def nota(slug, seccion, kicker, title, bajada, fecha, foto, alt, epigrafe, credito, parrafos, fuentes, relacionadas=(), minutos=None, extra_html=""):
    cuerpo = "\n".join(p if p.lstrip().startswith("<") else f"          <p>{p}</p>" for p in parrafos)
    if minutos is None:
        palabras = len(re.sub("<[^>]+>", " ", cuerpo).split())
        minutos = max(1, round(palabras / 200))
    rel = ""
    if relacionadas:
        rel = '        <div class="relacionadas">\n          <h2>Más de esta sección</h2>\n' + "\n".join(
            f'          <a href="{s}.html"><span class="k">{e(k)}</span>{e(t)}</a>' for s, k, t in relacionadas) + "\n        </div>\n"
    fuentes_html = " · ".join(f'<span class="fuente-nombre">{e(f)}</span>' for f in fuentes)
    out = head(title, bajada, seccion, slug, foto) + f'''<main class="wrap nota-wrap">
    <article>
      <p class="crumb"><a href="../index.html">Portada</a> · <a href="../index.html#{seccion}">{SECC_NOMBRE[seccion]}</a></p>
      <p class="nota-kicker">{e(kicker)}</p>
      <h1 class="nota-title">{e(title)}</h1>
      <p class="nota-bajada">{e(bajada)}</p>
      <p class="nota-meta"><span class="byline">Por Redacción InfoDataGGM</span> · {fecha} · {minutos} min de lectura</p>
      <div class="share-row" aria-label="Compartir (próximamente)">
        <span class="share-label">Compartir</span>
        <button type="button" class="share-btn" aria-disabled="true">X</button>
        <button type="button" class="share-btn" aria-disabled="true">WhatsApp</button>
        <button type="button" class="share-btn" aria-disabled="true">Facebook</button>
        <button type="button" class="share-btn" aria-disabled="true">Mail</button>
      </div>
      <figure class="nota-photo">
        <img src="../img/{foto}" alt="{e(alt)}" title="{e(epigrafe)} {e(credito)}">
        <figcaption class="epigrafe">{e(epigrafe)}</figcaption>
      </figure>
      <div class="nota-body">
{cuerpo}
      </div>
{extra_html}        <div class="fuente-box">
          <h2>Fuente</h2>
          <p>{fuentes_html}</p>
        </div>
{rel}    </article>
    ''' + ASIDE + FOOT
    open(f"{REPO}/notas/{slug}.html", "w", encoding="utf-8").write(out)
    try:
        import sys as _sys
        _tools = os.path.join(REPO, "tools")
        if _tools not in _sys.path:
            _sys.path.append(_tools)
        from publicar_x import encolar_si_pedido
        encolar_si_pedido(slug, title)
    except Exception:
        pass
    return f"notas/{slug}.html"

#!/usr/bin/env python3
"""Publica una nota de InfoDataGGM a partir de un issue creado con el formulario «Publicar nota en InfoDataGGM».

Lo corre el workflow .github/workflows/publicar-nota.yml. Usa el mismo generador y plantilla
que el equipo (tools/nota.py + notas/tregua-paso-congreso.html) y la misma cola de X
(tools/publicar_x.py).

Qué hace, en orden:
  1. Verifica que el issue lo abrió el dueño del repo o alguien con permiso de escritura.
  2. Lee el cuerpo del formulario y lo valida.
  3. Baja la foto (o usa una de img/biblioteca.md), la pasa a JPG de hasta 1600 px y la guarda en img/.
  4. Genera notas/<slug>.html y actualiza index.html (nota principal de la sección, «Últimos titulares»),
     sitemap.xml, img/biblioteca.md, img/CREDITOS.txt y, si se pidió, data/cola_x.json.
     NO toca la tapa (temas del día, destacados).
  5. Hace commit «Nota manual: <título>» y push a main (con reintentos si hubo cambios en el medio).
  6. Comenta en el issue con el link y lo cierra. Si algo falla, comenta el motivo en castellano y lo deja abierto.

Variables de entorno (nunca se imprimen): GITHUB_TOKEN, GITHUB_REPOSITORY, GITHUB_EVENT_PATH.
Modo de prueba local: NOTA_SIN_PUSH=1 (genera los archivos y no hace commit ni push ni comenta).
"""
from __future__ import annotations

import html
import io
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))
os.environ.pop("ENCOLAR_X", None)  # nota.py no debe encolar solo: lo hacemos acá, a pedido

import nota as generador  # noqa: E402  (tools/nota.py)

TZ = ZoneInfo("America/Argentina/Buenos_Aires")
BASE = "https://infodataggm.ar"
MARCADOR = "<!-- nota-publicada -->"
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
MES_CORTO = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

# Nombre que se ve en el formulario -> id de la sección en index.html
SECCIONES = {
    "provincias": "provincias",
    "mundo": "mundo",
    "negocios": "negocios",
    "politica": "politica",
    "economia": "economia",
    "tecnologia": "tecnologia",
    "mercados": "mercados",
    "mercados y finanzas": "mercados",
    "artes": "artes",
    "vida sana": "vida-sana",
    "salud": "salud",
    "deportes": "deportes",
}

HOSTS_FOTO = ("github.com", "githubusercontent.com", "githubassets.com")
MAX_BYTES_FOTO = 30 * 1024 * 1024
MAX_LADO = 1600


class NotaError(Exception):
    """Error que se le explica a Guillermo en el comentario del issue."""


# ───────────────────────── utilidades de texto ─────────────────────────

def _sin_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def slugify(s: str, maximo: int = 90) -> str:
    s = _sin_acentos(s).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if len(s) > maximo:
        s = s[:maximo].rsplit("-", 1)[0]
    return s or "nota"


def recortar(s: str, n: int) -> str:
    s = " ".join(s.split())
    if len(s) <= n:
        return s
    corte = s[:n].rsplit(" ", 1)[0].rstrip(",;:.-– ")
    return corte + "…"


def link_permitido(url: str) -> bool:
    """Solo ggmdata.ar, x.com/GGMDataAR y x.com/infodataggm."""
    try:
        p = urlparse(url if "://" in url else "https://" + url)
    except ValueError:
        return False
    host = (p.hostname or "").lower().removeprefix("www.")
    if host == "ggmdata.ar":
        return True
    if host == "x.com":
        primero = p.path.strip("/").split("/")[0].lower()
        return primero in ("ggmdataar", "infodataggm")
    return False


_LINK_RE = re.compile(
    r"\[([^\]\n]+)\]\(\s*(https?://[^\s)]+)\s*\)"      # [texto](url)
    r"|(https?://[^\s<>\"')\]]+)"                        # url suelta
    r"|(?<![\w@/.])(www\.[^\s<>\"')\]]+)"                # www.algo suelto
)


def inline(texto: str, quitados: list[str]) -> str:
    """Escapa HTML, aplica **negrita** y deja solo los links permitidos. Los demás se sacan."""
    partes: list[str] = []
    pos = 0

    def plano(t: str) -> str:
        t = html.escape(t, quote=False)
        return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)

    for m in _LINK_RE.finditer(texto):
        partes.append(plano(texto[pos:m.start()]))
        etiqueta, url_md, url_sola, url_www = m.groups()
        url = (url_md or url_sola or url_www).rstrip(".,;:!?")
        resto = (url_md or url_sola or url_www)[len(url):]
        if link_permitido(url):
            href = url if "://" in url else "https://" + url
            texto_link = etiqueta or url
            partes.append(
                f'<a href="{html.escape(href, quote=True)}" target="_blank" rel="noopener noreferrer">'
                f"{html.escape(texto_link, quote=False)}</a>{html.escape(resto, quote=False)}"
            )
        else:
            quitados.append(url)
            if etiqueta:  # [texto](url): queda el texto, sin link
                partes.append(plano(etiqueta))
            partes.append(html.escape(resto, quote=False))
        pos = m.end()
    partes.append(plano(texto[pos:]))
    return re.sub(r"(?<=\S) {2,}", " ", "".join(partes))


def sin_links(texto: str, quitados: list[str]) -> str:
    """Para campos de texto plano (título, bajada, epígrafe…): saca cualquier link."""
    def reemplazo(m: re.Match) -> str:
        etiqueta, url_md, url_sola, url_www = m.groups()
        quitados.append((url_md or url_sola or url_www).rstrip(".,;:!?"))
        return etiqueta or ""
    t = _LINK_RE.sub(reemplazo, texto)
    t = re.sub(r"\s+([,.;:])", r"\1", t)
    return " ".join(t.split())


def cuerpo_a_html(texto: str, quitados: list[str]) -> list[str]:
    """Párrafos separados por línea en blanco; «## » = subtítulo; «- » = lista."""
    out: list[str] = []
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    for bloque in re.split(r"\n\s*\n", texto.strip()):
        lineas = [l.rstrip() for l in bloque.split("\n") if l.strip()]
        if not lineas:
            continue
        if re.match(r"^#{2,3}\s+\S", lineas[0]):
            subtitulo = re.sub(r"^#{2,3}\s+", "", lineas[0]).strip()
            out.append(f"          <h2>{inline(subtitulo, quitados)}</h2>")
            lineas = lineas[1:]
            if not lineas:
                continue
        if all(re.match(r"^\s*[-*•]\s+\S", l) for l in lineas):
            items = [re.sub(r"^\s*[-*•]\s+", "", l) for l in lineas]
            out.append("          <ul>\n" + "\n".join(f"            <li>{inline(i, quitados)}</li>" for i in items) + "\n          </ul>")
            continue
        out.append(f"          <p>{inline(' '.join(l.strip() for l in lineas), quitados)}</p>")
    return out


# ───────────────────────── lectura del formulario ─────────────────────────

CAMPOS = {
    "titulo": "titulo",
    "bajada": "bajada",
    "seccion": "seccion",
    "kicker": "kicker",
    "texto de la nota": "texto",
    "fuente": "fuente",
    "foto": "foto",
    "epigrafe": "epigrafe",
    "credito": "credito",
    "publicar en x": "x",
}


def parsear_cuerpo(cuerpo: str) -> dict:
    cuerpo = cuerpo.replace("\r\n", "\n")
    datos: dict[str, str] = {}
    for m in re.finditer(r"^###\s+(.+?)\s*\n(.*?)(?=^###\s+|\Z)", cuerpo, re.S | re.M):
        etiqueta = _sin_acentos(m.group(1)).lower()
        etiqueta = re.sub(r"\(.*?\)|[^a-z ]", " ", etiqueta)
        etiqueta = " ".join(etiqueta.split())
        valor = m.group(2).strip()
        if valor == "_No response_":
            valor = ""
        for prefijo, clave in CAMPOS.items():
            if etiqueta == prefijo or etiqueta.startswith(prefijo + " "):
                datos[clave] = valor
                break
    return datos


def validar(d: dict) -> None:
    faltan = []
    nombres = {"titulo": "Título", "bajada": "Bajada", "seccion": "Sección", "texto": "Texto de la nota",
               "fuente": "Fuente", "foto": "Foto", "epigrafe": "Epígrafe de la foto", "credito": "Crédito de la foto"}
    for k, nombre in nombres.items():
        if not (d.get(k) or "").strip():
            faltan.append(nombre)
    if faltan:
        raise NotaError("Faltan estos campos obligatorios: " + ", ".join(faltan) + ".")
    sec = _sin_acentos(d["seccion"]).lower().strip()
    if sec not in SECCIONES:
        raise NotaError(f"No reconozco la sección «{d['seccion']}». Elegí una de la lista del formulario.")


# ───────────────────────── foto ─────────────────────────

def _buscar_url_foto(texto: str) -> str | None:
    for patron in (r"!\[[^\]]*\]\((https?://[^)\s]+)\)", r'<img[^>]+src="(https?://[^"]+)"', r"(https?://[^\s<>\"')]+)"):
        m = re.search(patron, texto)
        if m:
            return m.group(1)
    return None


def _token() -> str | None:
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or None


def descargar_foto(url: str) -> bytes:
    import requests
    host = (urlparse(url).hostname or "").lower()
    if not any(host == h or host.endswith("." + h) for h in HOSTS_FOTO):
        raise NotaError(
            "La foto tiene que subirse arrastrándola (o eligiéndola) dentro del cuadro «Foto» del formulario, "
            "o ser el nombre de un archivo de img/biblioteca.md. No acepto links de otros sitios."
        )
    intentos = [{}]
    if _token():
        intentos.append({"Authorization": f"Bearer {_token()}"})
    ultimo = ""
    for headers in intentos:
        try:
            r = requests.get(url, headers={"User-Agent": "infodataggm-nota-manual", **headers}, timeout=60, stream=True)
        except requests.RequestException as exc:
            ultimo = f"error de red ({type(exc).__name__})"
            continue
        if r.status_code != 200:
            ultimo = f"HTTP {r.status_code}"
            continue
        datos = r.raw.read(MAX_BYTES_FOTO + 1, decode_content=True)
        if len(datos) > MAX_BYTES_FOTO:
            raise NotaError("La foto pesa más de 30 MB. Probá con una más liviana.")
        return datos
    raise NotaError(f"No pude descargar la foto ({ultimo}). Volvé a subirla en el formulario.")


def procesar_foto(datos: bytes) -> bytes:
    try:
        from PIL import Image, ImageOps
        try:
            import pillow_heif  # fotos HEIC del iPhone
            pillow_heif.register_heif_opener()
        except ImportError:
            pass
        img = Image.open(io.BytesIO(datos))
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            fondo = Image.new("RGB", img.size, (255, 255, 255))
            fondo.paste(img, mask=img.split()[-1])
            img = fondo
        else:
            img = img.convert("RGB")
        img.thumbnail((MAX_LADO, MAX_LADO), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=85, optimize=True, progressive=True)  # sin EXIF (saca GPS y datos del celular)
        return buf.getvalue()
    except NotaError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise NotaError(f"No pude abrir la foto como imagen ({type(exc).__name__}). Subí un JPG, PNG o WebP.") from exc


# ───────────────────────── edición de archivos del sitio ─────────────────────────

def leer(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


def escribir(rel: str, texto: str) -> None:
    (REPO_ROOT / rel).write_text(texto, encoding="utf-8")


def tarjetas_seccion(index: str, sec: str) -> list[tuple[str, str, str]]:
    """Primeras dos notas de la sección (slug, kicker, título), para «Más de esta sección»."""
    a = index.index(f'<section class="section-block" id="{sec}"')
    b = index.index("</section>", a)
    res = []
    for m in re.finditer(r'<p class="kicker">(.*?)</p>\s*<h3><a href="notas/([^"]+)\.html">(.*?)</a></h3>', index[a:b], re.S):
        res.append((m.group(2), html.unescape(m.group(1)), html.unescape(m.group(3))))
        if len(res) == 2:
            break
    return [r for r in res if (REPO_ROOT / "notas" / f"{r[0]}.html").exists()]


def actualizar_index(d: dict) -> None:
    t = leer("index.html")
    e = lambda s: html.escape(s, quote=True)  # noqa: E731
    a = t.index(f'<section class="section-block" id="{d["sec"]}"')
    b = t.index("</section>", a)
    m = re.search(r'([ \t]*)<article class="card card-main">\n', t[a:b])
    if not m:
        raise NotaError(f"No encontré la nota principal de la sección {d['sec']} en index.html.")
    pos = a + m.start()
    fin = t.index("</article>", pos) + len("</article>")
    viejo = t[pos:fin]
    # La principal anterior pasa a chica y pierde la bajada, igual que en las ediciones extra del equipo
    dem = viejo.replace('class="card card-main"', 'class="card card-sm"', 1)
    dem = re.sub(r'\n[ \t]*<p class="dek">.*?</p>', "", dem, count=1, flags=re.S)
    nueva = f'''                                <article class="card card-main">
        <div class="ph has-photo"><img src="img/{d["foto"]}" alt="{e(d["alt"])}" title="{e(d["epigrafe_final"])} {e(d["credito"])}"></div>
          <p class="epigrafe">{e(d["epigrafe_final"])}</p>
        <div class="card-body">
          <p class="kicker">{e(d["kicker"])}</p>
          <h3><a href="notas/{d["slug"]}.html">{e(d["titulo"])}</a></h3>
          <p class="dek">{e(d["dek"])}</p>
          <p class="by">{d["by"]}</p>
        </div>
      </article>
{dem.lstrip()}'''
    t = t[:pos] + nueva + t[fin:]
    # Últimos titulares: arriba de todo
    k = t.index('<div class="breaking-track">')
    k = t.index("\n", k) + 1
    item = (f'        <a class="breaking-item" href="notas/{d["slug"]}.html"><time datetime="{d["iso"]}">{d["corta"]}</time> '
            f'<span>{e(d["ticker"])}</span></a>\n')
    t = t[:k] + item + t[k:]
    escribir("index.html", t)


def actualizar_sitemap(slug: str, iso: str) -> None:
    t = leer("sitemap.xml")
    loc = f"{BASE}/notas/{slug}.html"
    if loc in t:
        return
    bloque = (f"  <url>\n    <loc>{loc}</loc>\n    <lastmod>{iso}</lastmod>\n"
              "    <changefreq>weekly</changefreq>\n    <priority>0.8</priority>\n  </url>\n")
    t = t.replace("</urlset>", bloque + "</urlset>", 1)
    escribir("sitemap.xml", t)


def _fecha_larga(hoy: datetime) -> str:
    return f"{hoy.day} de {MESES[hoy.month - 1]} de {hoy.year}"


def registrar_foto_nueva(archivo: str, d: dict, hoy: datetime, kb: int) -> None:
    B = "`"
    t = leer("img/biblioteca.md")
    autor = d["credito_corto"]
    etiquetas = f'{d["sec_nombre"].lower()}, nota manual'
    desc = f'{d["titulo"]} ({hoy.strftime("%d/%m/%Y")})'
    fila = f"| {B}{archivo}{B} | {etiquetas} | {autor} | Ver crédito | {B}portada (index.html){B}, {B}notas/{d['slug']}.html{B} |"
    lineas = t.split("\n")
    ult = max((i for i, l in enumerate(lineas) if l.startswith("| `")), default=None)
    if ult is None:
        raise NotaError("No pude ubicar la tabla de img/biblioteca.md.")
    lineas.insert(ult + 1, fila)
    t = "\n".join(lineas).rstrip("\n")
    t += (f"\n\n### {B}{archivo}{B}\n\n- **Etiquetas:** {etiquetas}\n- **Autor:** {autor}\n- **Licencia:** ver crédito\n"
          f"- **Origen:** subida manual desde el formulario de notas\n- **Uso:**\n  - {B}portada (index.html){B}\n"
          f"  - {B}notas/{d['slug']}.html{B} — {desc}\n")
    t = re.sub(r"Total: \*\*(\d+)\*\* imágenes catalogadas\. Actualizado el [^.]*\.",
               lambda m: f"Total: **{int(m.group(1)) + 1}** imágenes catalogadas. Actualizado el {_fecha_larga(hoy)}.", t, count=1)
    escribir("img/biblioteca.md", t)
    c = leer("img/CREDITOS.txt").rstrip("\n")
    c += f"\n\n{archivo} ({kb} KB)\n  Foto: {autor}\n  Origen: subida manual desde el formulario de notas ({d['slug']})\n"
    escribir("img/CREDITOS.txt", c)


def registrar_foto_existente(archivo: str, d: dict, hoy: datetime) -> None:
    B = "`"
    t = leer("img/biblioteca.md")
    desc = f'{d["titulo"]} ({hoy.strftime("%d/%m/%Y")})'
    uso = f"{B}notas/{d['slug']}.html{B}"
    m = re.search(r"^\| " + B + re.escape(archivo) + B + r" .*\|\s*$", t, re.M)
    if not m:
        return
    fila = m.group(0).rstrip()
    t = t.replace(fila, fila[:-1].rstrip() + ", " + uso + " |", 1)
    i = t.find("### " + B + archivo + B)
    if i >= 0:
        j = t.find("\n### ", i + 5)
        j = len(t) if j < 0 else j
        bloque = t[i:j].rstrip("\n") + f"\n  - {uso} — {desc}\n" + ("\n" if j < len(t) else "")
        t = t[:i] + bloque + t[j:]
    escribir("img/biblioteca.md", t)


def encolar_x(slug: str, titulo: str) -> str:
    import publicar_x
    texto = publicar_x.armar_texto(slug, titulo)
    if publicar_x.x_len(texto) > 280:
        sobra = publicar_x.x_len(texto) - 280
        titulo = recortar(titulo, max(20, len(titulo) - sobra - 1))
        texto = publicar_x.armar_texto(slug, titulo)
        while publicar_x.x_len(texto) > 280:
            titulo = recortar(titulo, len(titulo) - 5)
            texto = publicar_x.armar_texto(slug, titulo)
    publicar_x.encolar(slug, texto)
    return texto


# ───────────────────────── armado completo ─────────────────────────

def generar(d: dict, foto_jpg: bytes | None, hoy: datetime) -> dict:
    """Escribe todos los archivos de la nota sobre el árbol actual. Devuelve datos para el comentario."""
    sec = SECCIONES[_sin_acentos(d["seccion"]).lower().strip()]
    d = dict(d)
    d["sec"] = sec
    d["sec_nombre"] = generador.SECC_NOMBRE[sec]
    d["kicker"] = d.get("kicker") or d["sec_nombre"]

    # slug sin pisar notas existentes
    base = slugify(d["titulo"])
    slug, n = base, 2
    while (REPO_ROOT / "notas" / f"{slug}.html").exists():
        slug = f"{base}-{n}"
        n += 1
    d["slug"] = slug

    # foto
    if foto_jpg is not None:
        archivo = f"{slugify(d['titulo'], 60)}.jpg"
        if (REPO_ROOT / "img" / archivo).exists():
            archivo = f"{slug}.jpg"
        (REPO_ROOT / "img").mkdir(exist_ok=True)
        (REPO_ROOT / "img" / archivo).write_bytes(foto_jpg)
        d["foto"] = archivo
        nueva_foto = True
    else:
        archivo = d["foto"]
        nueva_foto = False

    cred = d["credito"].strip()
    cred_corto = re.sub(r"^\s*foto\s*:\s*", "", cred, flags=re.I).strip()
    d["credito_corto"] = cred_corto
    d["credito"] = "Foto: " + cred_corto
    epi = d["epigrafe"].strip()
    if not re.search(r"[.!?…]$", epi):
        epi += "."
    # «Autor / Sitio (CC BY 4.0)» -> «(Autor / Sitio, CC BY 4.0)», como en el resto del diario
    cred_epi = re.sub(r"\s*\(([^()]*)\)\s*$", r", \1", cred_corto)
    d["epigrafe_final"] = f"{epi} ({cred_epi})"
    d["alt"] = d["epigrafe"].strip()

    fecha = _fecha_larga(hoy)
    d["iso"] = hoy.strftime("%Y-%m-%d")
    d["corta"] = f"{hoy.day} {MES_CORTO[hoy.month - 1]}"
    d["by"] = f"{hoy.day} {MES_CORTO[hoy.month - 1]} {hoy.year}"
    d["dek"] = recortar(d["bajada"], 240)
    d["ticker"] = recortar(d["titulo"], 120)

    index = leer("index.html")
    relacionadas = tarjetas_seccion(index, sec)
    fuentes = [re.sub(r"^\s*[-*•]\s+", "", l).strip() for l in d["fuente_texto"].split("\n") if l.strip()]
    fuentes = [f for f in fuentes if f]

    generador.nota(
        slug=slug, seccion=sec, kicker=d["kicker"], title=d["titulo"], bajada=d["bajada"], fecha=fecha,
        foto=d["foto"], alt=d["alt"], epigrafe=d["epigrafe_final"], credito=d["credito"],
        parrafos=d["parrafos"], fuentes=fuentes, relacionadas=relacionadas,
    )
    actualizar_index(d)
    actualizar_sitemap(slug, d["iso"])
    if nueva_foto:
        registrar_foto_nueva(archivo, d, hoy, max(1, len(foto_jpg) // 1024))
    else:
        registrar_foto_existente(archivo, d, hoy)
    texto_x = encolar_x(slug, d["titulo"]) if d["x"] else None
    return {"slug": slug, "url": f"{BASE}/notas/{slug}.html", "texto_x": texto_x, "titulo": d["titulo"],
            "archivos": ["index.html", "sitemap.xml", f"notas/{slug}.html"]}


def preparar_datos(form: dict) -> tuple[dict, bytes | None, list[str]]:
    """Valida el formulario, limpia los textos y resuelve la foto. Devuelve (datos, jpg|None, avisos)."""
    validar(form)
    quitados: list[str] = []
    d = {
        "titulo": sin_links(form["titulo"], quitados),
        "bajada": sin_links(form["bajada"], quitados),
        "seccion": form["seccion"],
        "kicker": sin_links(form.get("kicker", ""), quitados),
        "epigrafe": sin_links(form["epigrafe"], quitados),
        "credito": sin_links(form["credito"], quitados),
        "fuente_texto": "\n".join(sin_links(l, quitados) for l in form["fuente"].replace("\r", "").split("\n")),
        "x": _sin_acentos(form.get("x", "")).lower().startswith("si"),
    }
    if not d["fuente_texto"].strip():
        raise NotaError("El campo «Fuente» quedó vacío (si solo había links, no se pueden publicar). Escribí el nombre de la fuente.")
    d["parrafos"] = cuerpo_a_html(form["texto"], quitados)
    if not d["parrafos"]:
        raise NotaError("El texto de la nota está vacío.")

    foto_txt = form["foto"].strip()
    url = _buscar_url_foto(foto_txt)
    foto_jpg = None
    if url:
        foto_jpg = procesar_foto(descargar_foto(url))
        d["foto"] = ""
    else:
        nombre = foto_txt.strip().strip("`").strip()
        nombre = re.sub(r"^(\./)?img/", "", nombre)
        if not re.fullmatch(r"[A-Za-z0-9._-]+\.(jpg|jpeg|png|webp)", nombre):
            raise NotaError("No encontré la foto. Arrastrá una imagen dentro del cuadro «Foto» o escribí el nombre exacto de un archivo de img/biblioteca.md (por ejemplo: senado.jpg).")
        if not (REPO_ROOT / "img" / nombre).exists() or f"`{nombre}`" not in leer("img/biblioteca.md"):
            raise NotaError(f"La imagen «{nombre}» no está en la biblioteca (img/biblioteca.md). Revisá el nombre o subí la foto arrastrándola.")
        d["foto"] = nombre
    avisos = []
    if quitados:
        avisos.append("Saqué estos links porque solo se permiten ggmdata.ar, x.com/GGMDataAR y x.com/infodataggm: "
                      + ", ".join(f"`{u}`" for u in sorted(set(quitados))))
    return d, foto_jpg, avisos


# ───────────────────────── git ─────────────────────────

def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {args[0]} falló: {r.stderr.strip()[:300]}")
    return r


def commit_y_push(d: dict, foto_jpg: bytes | None, hoy: datetime) -> dict:
    git("config", "user.name", "InfoDataGGM · nota manual")
    git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
    ultimo_error = ""
    for intento in range(1, 6):
        # Partimos siempre de lo último de main: si hubo cambios en el medio (cron de X, otra nota), se regenera sobre eso.
        git("fetch", "origin", "main")
        git("reset", "--hard", "origin/main")
        git("clean", "-fdq", "--", "notas", "img")
        res = generar(d, foto_jpg, hoy)
        git("add", "-A", "--", "index.html", "sitemap.xml", "notas", "img", "data/cola_x.json")
        git("commit", "-m", f"Nota manual: {d['titulo']}")
        p = git("push", "origin", "HEAD:main", check=False)
        if p.returncode == 0:
            res["commit"] = git("rev-parse", "HEAD").stdout.strip()
            return res
        ultimo_error = p.stderr.strip()[-300:]
        print(f"Push rechazado (intento {intento}/5): {ultimo_error}", file=sys.stderr)
        time.sleep(3 * intento)
    raise RuntimeError("No pude subir la nota después de 5 intentos: " + ultimo_error)


# ───────────────────────── API de GitHub ─────────────────────────

class GH:
    def __init__(self, repo: str):
        import requests
        self.s = requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {_token()}", "Accept": "application/vnd.github+json",
                               "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "infodataggm-nota-manual"})
        self.api = f"https://api.github.com/repos/{repo}"
        self.repo = repo

    def get(self, path: str, **kw):
        return self.s.get(self.api + path, timeout=30, **kw)

    def issue(self, n: int) -> dict:
        r = self.get(f"/issues/{n}")
        r.raise_for_status()
        return r.json()

    def comentar(self, n: int, texto: str) -> None:
        self.s.post(self.api + f"/issues/{n}/comments", json={"body": texto}, timeout=30).raise_for_status()

    def comentarios(self, n: int) -> list[dict]:
        r = self.get(f"/issues/{n}/comments", params={"per_page": 100})
        r.raise_for_status()
        return r.json()

    def patch(self, n: int, **campos) -> None:
        self.s.patch(self.api + f"/issues/{n}", json=campos, timeout=30).raise_for_status()

    def sacar_label(self, n: int, label: str) -> None:
        self.s.delete(self.api + f"/issues/{n}/labels/{label}", timeout=30)

    def puede_escribir(self, login: str) -> bool:
        if login.lower() == self.repo.split("/")[0].lower():
            return True
        r = self.get(f"/collaborators/{login}/permission")
        return r.status_code == 200 and r.json().get("permission") in ("admin", "maintain", "write")


def main() -> int:
    sin_push = os.environ.get("NOTA_SIN_PUSH") == "1"
    repo = os.environ.get("GITHUB_REPOSITORY", "infodataggm/infodataggm")
    evento = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8")) if os.environ.get("GITHUB_EVENT_PATH") else {}
    n = int((evento.get("issue") or {}).get("number") or os.environ.get("ISSUE_NUMBER") or 0)
    if not n:
        print("No hay número de issue.", file=sys.stderr)
        return 1
    gh = GH(repo)
    issue = gh.issue(n)
    etiquetas = {l["name"] for l in issue.get("labels", [])}
    if "nota" not in etiquetas:
        print("El issue no viene del formulario de notas (falta la etiqueta «nota»). Ignorado.")
        return 0
    if not gh.puede_escribir(issue["user"]["login"]):
        print(f"Issue de {issue['user']['login']}, sin permiso de escritura. Ignorado.")
        return 0
    if issue["state"] != "open" or any(MARCADOR in (c.get("body") or "") for c in gh.comentarios(n)):
        print("El issue ya está publicado o cerrado. Nada que hacer.")
        return 0

    try:
        form = parsear_cuerpo(issue.get("body") or "")
        d, foto_jpg, avisos = preparar_datos(form)
        hoy = datetime.now(TZ)
        if sin_push:
            res = generar(d, foto_jpg, hoy)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0
        res = commit_y_push(d, foto_jpg, hoy)
    except NotaError as exc:
        _fallo(gh, n, str(exc), sin_push)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"Error inesperado: {type(exc).__name__}: {exc}", file=sys.stderr)
        _fallo(gh, n, "Hubo un error técnico al armar o subir la nota "
                      f"({type(exc).__name__}). No se publicó nada. Probá de nuevo agregando la etiqueta «publicar» "
                      "(si ya la tiene, sacala y volvé a ponerla). Si se repite, avisale a tu asistente.", sin_push)
        return 1

    lineas = [MARCADOR, f"✅ **Nota publicada.** Ya está online (puede tardar uno o dos minutos en aparecer):", "", res["url"], ""]
    if res["texto_x"]:
        lineas += ["Quedó encolada para @infodataggm. Se publica en X sola, en el próximo turno libre de la cola.", ""]
    else:
        lineas += ["No se encoló en X (no tildaste esa opción).", ""]
    lineas += [f"Commit: `{res['commit'][:10]}`"] + (["", "⚠️ " + " ".join(avisos)] if avisos else [])
    gh.comentar(n, "\n".join(lineas))
    gh.patch(n, state="closed", state_reason="completed", title=f"Nota publicada: {res['titulo']}"[:240])
    print("Publicada:", res["url"])
    return 0


def _fallo(gh: GH, n: int, motivo: str, sin_push: bool) -> None:
    print("FALLO:", motivo, file=sys.stderr)
    if sin_push:
        return
    gh.comentar(n, "❌ **No pude publicar la nota.**\n\n" + motivo +
                "\n\nEl issue sigue abierto. Corregí lo que haga falta (con **Edit** en el primer mensaje) y agregá la etiqueta "
                "**publicar** para que se intente de nuevo.")
    gh.sacar_label(n, "publicar")


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Arma data/tapa.json (y el HTML de respaldo en index.html) a partir de slugs de notas.

Ejemplo:
  python /workspace/infodataggm/tools/tapa.py \\
    --edicion 2026-11-28 \\
    --lead tidm-rechazo-medidas-sea-lion-28-noviembre \\
    --secundarias emae-septiembre-2026-indec extraordinarias-diciembre-presupuesto-paso \\
    --abajo mercados-cierre-semanal-27-noviembre supermercados-septiembre-2026-indec \\
    --hoy tidm-rechazo-medidas-sea-lion-28-noviembre emae-septiembre-2026-indec \\
         extraordinarias-diciembre-presupuesto-paso mercados-cierre-semanal-27-noviembre \\
         supermercados-septiembre-2026-indec
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if (HERE.parent / "index.html").exists():
    REPO = HERE.parent  # repo/tools/tapa.py
elif (HERE.parent / "repo" / "index.html").exists():
    REPO = HERE.parent / "repo"  # /workspace/infodataggm/tools/tapa.py
else:
    REPO = Path("/workspace/infodataggm/repo")
NOTAS = REPO / "notas"
OUT_JSON = REPO / "data" / "tapa.json"
INDEX = REPO / "index.html"
MARK_START = "<!-- tapa:start -->"
MARK_END = "<!-- tapa:end -->"
HOY_START = "<!-- notas-hoy:start -->"
HOY_END = "<!-- notas-hoy:end -->"


def e(s: str) -> str:
    return html.escape(s or "", quote=True)


def leer_nota(slug: str) -> dict:
    path = NOTAS / f"{slug}.html"
    if not path.exists():
        raise SystemExit(f"No existe la nota: {path}")
    t = path.read_text(encoding="utf-8")
    def rx(pat, flags=0):
        m = re.search(pat, t, flags)
        return re.sub(r"<[^>]+>", "", m.group(1)).strip() if m else ""
    titulo = rx(r'<h1 class="nota-title">(.*?)</h1>', re.S)
    bajada = rx(r'<p class="nota-bajada">(.*?)</p>', re.S)
    kicker = rx(r'<p class="nota-kicker">(.*?)</p>', re.S)
    img = re.search(
        r'<figure class="nota-photo">\s*<img src="([^"]+)" alt="([^"]*)"(?: title="([^"]*)")?',
        t,
        re.S,
    )
    cap = rx(r'<figcaption class="epigrafe">(.*?)</figcaption>', re.S)
    if not titulo or not img:
        raise SystemExit(f"No pude leer título o imagen de {slug}")
    src = img.group(1).replace("../", "")
    return {
        "slug": slug,
        "href": f"notas/{slug}.html",
        "kicker": kicker,
        "titulo": titulo,
        "bajada": bajada,
        "imagen": src,
        "alt": img.group(2) or "",
        "credito": cap or (img.group(3) or ""),
    }


def recortar(texto: str, n: int = 280) -> str:
    texto = " ".join(texto.split())
    if len(texto) <= n:
        return texto
    corte = texto[: n + 1]
    if " " in corte:
        corte = corte.rsplit(" ", 1)[0]
    return corte.rstrip(".,;:") + "…"


def build(edicion: str, lead: str, secundarias: list[str], abajo: list[str], hoy: list[str]) -> dict:
    hoy = hoy or [lead] + secundarias + abajo
    return {
        "edicion": edicion,
        "lead": leer_nota(lead),
        "secundarias": [leer_nota(s) for s in secundarias],
        "abajo": [leer_nota(s) for s in abajo],
        "notas_hoy": [leer_nota(s) for s in hoy],
    }


def html_story(item: dict, kind: str) -> str:
    img = f'<img src="{e(item["imagen"])}" alt="{e(item["alt"])}">'
    cred = f'<p class="tapa-credito">{e(item["credito"])}</p>' if item.get("credito") else ""
    kicker = f'<p class="tapa-kicker">{e(item["kicker"])}</p>' if item.get("kicker") else ""
    href = e(item["href"])
    titulo = e(item["titulo"])
    bajada = e(item["bajada"] if kind == "lead" else recortar(item.get("bajada") or "", 220))
    if kind == "lead":
        return f'''        <article class="tapa-lead">
          {kicker}
          <h2><a href="{href}">{titulo}</a></h2>
          <p class="tapa-bajada">{bajada}</p>
          <a class="tapa-foto" href="{href}">{img}</a>
          {cred}
        </article>'''
    if kind == "sec":
        return f'''        <article class="tapa-sec">
          {kicker}
          <h3><a href="{href}">{titulo}</a></h3>
          <p>{bajada}</p>
        </article>'''
    # abajo
    return f'''      <article class="tapa-abajo-item">
        <div class="tapa-abajo-texto">
          {kicker}
          <h3><a href="{href}">{titulo}</a></h3>
          <p>{bajada}</p>
        </div>
        <a class="tapa-foto" href="{href}">{img}</a>
      </article>'''


def html_tapa(data: dict, fecha_visible: str) -> str:
    secs = "\n".join(html_story(s, "sec") for s in data["secundarias"])
    abajo = "\n".join(html_story(s, "abajo") for s in data["abajo"])
    return f'''{MARK_START}
  <section class="tapa" id="portada" aria-label="Tapa del día">
    <div class="wrap">
      <p class="tapa-sello">Tapa del día</p>
      <div class="tapa-bylines">
        <div class="tapa-byline">
          <span class="tapa-avatar" aria-hidden="true">GM</span>
          <span><strong>Guillermo Monzón</strong> · Redactor y Propietario</span>
        </div>
        <!-- Segunda firma: completar solo cuando haya una persona confirmada, con foto de la biblioteca y su crédito. No inventar nombres. -->
      </div>
      <div class="tapa-masthead">
        <a class="wordmark tapa-wordmark" href="#portada">InfoData<span class="bar" aria-hidden="true"></span><span class="ggm">GGM</span></a>
        <p class="tapa-lema">
          <span class="tapa-chart" aria-hidden="true"></span>
          Diario informativo digital
        </p>
      </div>
      <div class="tapa-dateline">
        <time class="fecha-auto" id="fecha-tapa" data-formato="larga" datetime="{e(data["edicion"])}">{e(fecha_visible)}</time>
        <span class="tapa-soporte">
          <svg class="tapa-ico" viewBox="0 0 24 16" width="22" height="14" aria-hidden="true"><rect x="1" y="1" width="16" height="11" rx="1.2" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M5 15h8M8 12v3" stroke="currentColor" stroke-width="1.4" fill="none"/><rect x="18" y="3" width="5" height="9" rx="1" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>
          <a href="https://infodataggm.ar">www.infodataggm.ar</a>
        </span>
      </div>
      <div class="tapa-grid" id="tapa-grid">
{html_story(data["lead"], "lead")}
        <div class="tapa-side">
{secs}
        </div>
      </div>
      <div class="tapa-abajo" id="tapa-abajo">
{abajo}
      </div>
    </div>
  </section>
{MARK_END}'''


def html_hoy(data: dict) -> str:
    cards = []
    for item in data["notas_hoy"]:
        cards.append(
            f'''        <article class="hoy-card">
          <a href="{e(item["href"])}">
            <img src="{e(item["imagen"])}" alt="{e(item["alt"])}">
            <p class="tapa-kicker">{e(item["kicker"])}</p>
            <h3>{e(item["titulo"])}</h3>
          </a>
        </article>'''
        )
    return f'''{HOY_START}
  <section class="notas-hoy" id="notas-hoy" aria-label="Las notas de hoy">
    <div class="wrap">
      <header class="hoy-head">
        <h2>Las notas de hoy</h2>
        <p id="hoy-edicion">Edición del {e(fecha_fallback(data["edicion"]))}.</p>
      </header>
      <div class="hoy-grid" id="hoy-grid">
{chr(10).join(cards)}
      </div>
    </div>
  </section>
{HOY_END}'''


def fecha_fallback(edicion: str) -> str:
    # Solo un respaldo estático; el navegador la reemplaza por la fecha de hoy en Córdoba.
    meses = ["enero","febrero","marzo","abril","mayo","junio","julio","agosto","septiembre","octubre","noviembre","diciembre"]
    dias = ["Lunes","Martes","Miércoles","Jueves","Viernes","Sábado","Domingo"]
    y, m, d = (int(x) for x in edicion.split("-"))
    # weekday: 2026-11-28 is Saturday
    from datetime import date
    wd = date(y, m, d).weekday()
    return f"{dias[wd]} {d} de {meses[m-1]} de {y}"


def patch_index(data: dict) -> None:
    t = INDEX.read_text(encoding="utf-8")
    fecha = fecha_fallback(data["edicion"])
    tapa = html_tapa(data, fecha)
    hoy = html_hoy(data)
    if MARK_START in t and MARK_END in t:
        t = t[: t.index(MARK_START)] + tapa + t[t.index(MARK_END) + len(MARK_END) :]
    else:
        raise SystemExit("No encontré los marcadores de la tapa en index.html")
    if HOY_START in t and HOY_END in t:
        t = t[: t.index(HOY_START)] + hoy + t[t.index(HOY_END) + len(HOY_END) :]
    else:
        raise SystemExit("No encontré los marcadores de Las notas de hoy en index.html")
    INDEX.write_text(t, encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Arma la tapa del día de InfoDataGGM")
    ap.add_argument("--edicion", required=True, help="YYYY-MM-DD de la edición")
    ap.add_argument("--lead", required=True)
    ap.add_argument("--secundarias", nargs="+", required=True)
    ap.add_argument("--abajo", nargs="+", default=[])
    ap.add_argument("--hoy", nargs="+", default=[])
    ap.add_argument("--no-index", action="store_true", help="Solo escribe el JSON")
    args = ap.parse_args()
    data = build(args.edicion, args.lead, args.secundarias, args.abajo, args.hoy)
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Escrito {OUT_JSON}")
    if not args.no_index:
        patch_index(data)
        print(f"Actualizado el respaldo en {INDEX}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

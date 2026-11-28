#!/usr/bin/env python3
"""Actualiza data/indicadores.json para la cinta de la portada de InfoDataGGM.

Fuentes (todas públicas y gratuitas, sin autenticación):
  - BCRA API Estadísticas monetarias v4.0:
      id 4  tipo de cambio minorista (promedio vendedor)
      id 5  tipo de cambio mayorista de referencia (Com. A 3500)
      id 1  reservas internacionales
      id 44 tasa TAMAR de bancos privados (TNA)
      id 27 inflación mensual (IPC, que el BCRA republica del INDEC)
    La serie «tasa de interés de política monetaria» (id 160) dejó de
    actualizarse el 10/07/2025; no se publica un valor vencido.
  - dólar blue: dolarapi.com
  - riesgo país: api.argentinadatos.com (EMBI Argentina)

Si una fuente falla, se conserva el valor anterior de ese indicador.
No modifica index.html ni las notas (evita conflictos con publicaciones).
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "indicadores.json"
TZ = ZoneInfo("America/Argentina/Cordoba")
UA = "InfoDataGGM/1.0 (https://infodataggm.ar; cinta de indicadores)"
TIMEOUT = 25

MESES = (
    "ene.",
    "feb.",
    "mar.",
    "abr.",
    "may.",
    "jun.",
    "jul.",
    "ago.",
    "sept.",
    "oct.",
    "nov.",
    "dic.",
)


def now_iso() -> str:
    return datetime.now(TZ).replace(microsecond=0).isoformat()


def get_json(url: str):
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "Accept-Language": "es-AR",
            "User-Agent": UA,
        },
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.load(resp)


def load_prev() -> dict:
    if not OUT.exists():
        return {"items": []}
    try:
        return json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"items": []}


def prev_item(prev: dict, item_id: str) -> dict | None:
    for it in prev.get("items") or []:
        if it.get("id") == item_id:
            return it
    return None


def fecha_corta(iso_date: str) -> str:
    d = datetime.strptime(iso_date[:10], "%Y-%m-%d")
    return f"{d.day:02d}/{d.month:02d}"


def fecha_mes(iso_date: str) -> str:
    d = datetime.strptime(iso_date[:10], "%Y-%m-%d")
    return f"{MESES[d.month - 1]} {d.year}"


def iso_from_utc(ts: str) -> str:
    raw = ts.replace("Z", "+00:00")
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(TZ).date().isoformat()


def ar_miles(n: int) -> str:
    s = f"{int(n):d}"
    out = []
    while s:
        out.append(s[-3:])
        s = s[:-3]
    return ".".join(reversed(out))


def ar_decimal(n: float, decimals: int) -> str:
    sign = "-" if n < 0 else ""
    n = abs(n)
    q = 10 ** decimals
    n = round(n + 1e-12, decimals)
    entero = int(n)
    frac = int(round((n - entero) * q))
    if decimals == 0:
        return sign + ar_miles(entero)
    frac_s = str(frac).zfill(decimals)
    return f"{sign}{ar_miles(entero)},{frac_s}"


def dinero(n: float, decimals: int = 0) -> str:
    return f"${ar_decimal(n, decimals)}"


def bcra_ultimo(id_variable: int) -> tuple[str, float]:
    url = f"https://api.bcra.gob.ar/estadisticas/v4.0/monetarias/{id_variable}?limit=5"
    data = get_json(url)
    results = data.get("results") or []
    if not results:
        raise RuntimeError(f"BCRA id {id_variable}: sin results")
    first = results[0]
    detalle = first.get("detalle") or []
    if not detalle:
        # Algunos clientes viejos devolvían lista plana
        if "fecha" in first and "valor" in first:
            return first["fecha"][:10], float(first["valor"])
        raise RuntimeError(f"BCRA id {id_variable}: sin detalle")
    # La API v4 devuelve el detalle en orden descendente (más reciente primero).
    fila = max(detalle, key=lambda x: x.get("fecha") or "")
    return fila["fecha"][:10], float(fila["valor"])


def fetch_officials() -> dict:
    out: dict[str, tuple[str, float]] = {}
    errors: list[str] = []
    mapping = {
        "dolar_oficial": 4,
        "dolar_mayorista": 5,
        "reservas": 1,
        "tasa_tamar": 44,
        "inflacion": 27,
    }
    for key, vid in mapping.items():
        try:
            out[key] = bcra_ultimo(vid)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{key} (BCRA {vid}): {exc}")
    try:
        blue = get_json("https://dolarapi.com/v1/dolares/blue")
        fecha = iso_from_utc(blue.get("fechaActualizacion") or blue.get("fecha"))
        out["dolar_blue"] = (fecha, float(blue["venta"]))
    except Exception as exc:  # noqa: BLE001
        errors.append(f"dolar_blue (dolarapi.com): {exc}")
    try:
        rp = get_json("https://api.argentinadatos.com/v1/finanzas/indices/riesgo-pais/ultimo")
        out["riesgo_pais"] = (rp["fecha"][:10], float(rp["valor"]))
    except Exception as exc:  # noqa: BLE001
        errors.append(f"riesgo_pais (argentinadatos): {exc}")
    return out, errors


def build_items(values: dict, prev: dict) -> tuple[list[dict], list[str]]:
    specs = [
        {
            "id": "dolar_oficial",
            "label": "Dólar oficial venta",
            "fuente": "BCRA, tipo de cambio minorista (promedio vendedor)",
            "href": "notas/mercados-cierre-semanal-27-noviembre.html",
            "fmt": lambda fecha, valor: {
                "valor": dinero(valor, 0),
                "fecha_corta": fecha_corta(fecha),
            },
        },
        {
            "id": "dolar_mayorista",
            "label": "Dólar mayorista",
            "fuente": "BCRA, tipo de cambio mayorista de referencia (Com. A 3500)",
            "href": "notas/mercados-cierre-semanal-27-noviembre.html",
            "fmt": lambda fecha, valor: {
                "valor": dinero(valor, 2),
                "fecha_corta": fecha_corta(fecha),
            },
        },
        {
            "id": "dolar_blue",
            "label": "Dólar blue venta",
            "fuente": "dolarapi.com",
            "href": "notas/mercados-cierre-semanal-27-noviembre.html",
            "fmt": lambda fecha, valor: {
                "valor": dinero(valor, 0),
                "fecha_corta": fecha_corta(fecha),
            },
        },
        {
            "id": "riesgo_pais",
            "label": "Riesgo país",
            "fuente": "ArgentinaDatos, índice EMBI Argentina (J.P. Morgan)",
            "href": "notas/mercados-cierre-semanal-27-noviembre.html",
            "fmt": lambda fecha, valor: {
                "valor": ar_miles(int(round(valor))),
                "fecha_corta": fecha_corta(fecha),
            },
        },
        {
            "id": "reservas",
            "label": "Reservas",
            "fuente": "BCRA, reservas internacionales (millones de dólares, cifras provisorias)",
            "href": None,
            "fmt": lambda fecha, valor: {
                "valor": f"US$ {ar_miles(int(round(valor)))} M",
                "fecha_corta": fecha_corta(fecha),
            },
        },
        {
            "id": "tasa_tamar",
            "label": "Tasa TAMAR",
            "fuente": "BCRA, tasa TAMAR de bancos privados (porcentaje nominal anual). La serie de tasa de política monetaria no se actualiza desde el 10/07/2025.",
            "href": None,
            "fmt": lambda fecha, valor: {
                "valor": f"{ar_decimal(valor, 2)}%",
                "fecha_corta": fecha_corta(fecha),
            },
        },
        {
            "id": "inflacion",
            "label": "Inflación",
            "fuente": "INDEC, IPC nacional (serie republicada por el BCRA)",
            "href": "notas/ipc-octubre-2026.html",
            "fmt": lambda fecha, valor: {
                "valor": f"{ar_decimal(valor, 1)}%",
                "fecha_corta": fecha_mes(fecha),
            },
        },
    ]

    used_prev = []
    items = []
    for spec in specs:
        item_id = spec["id"]
        if item_id in values:
            fecha, valor = values[item_id]
            formatted = spec["fmt"](fecha, valor)
            item = {
                "id": item_id,
                "label": spec["label"],
                "valor": formatted["valor"],
                "fecha": fecha,
                "fecha_corta": formatted["fecha_corta"],
                "fuente": spec["fuente"],
                "href": spec["href"],
            }
            items.append(item)
        else:
            old = prev_item(prev, item_id)
            if old:
                items.append(old)
                used_prev.append(item_id)
            else:
                used_prev.append(f"{item_id} (sin valor previo)")
    return items, used_prev


def items_payload(items: list[dict]) -> list[tuple]:
    """Compara el contenido visible, sin el timestamp de corrida."""
    keys = ("id", "label", "valor", "fecha", "fecha_corta", "fuente", "href")
    return [tuple(it.get(k) for k in keys) for it in items]


def main() -> int:
    prev = load_prev()
    values, errors = fetch_officials()
    items, used_prev = build_items(values, prev)
    if not items:
        print("ERROR: no se pudo armar ningún indicador.", file=sys.stderr)
        for err in errors:
            print(" -", err, file=sys.stderr)
        return 1

    payload = {
        "actualizado": now_iso(),
        "zona": "America/Argentina/Cordoba",
        "items": items,
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    new_cmp = items_payload(items)
    old_cmp = items_payload(prev.get("items") or [])
    if new_cmp == old_cmp and OUT.exists():
        print("Sin cambios en los valores de la cinta.")
        if errors:
            print("Avisos:")
            for err in errors:
                print(" -", err)
        if used_prev:
            print("Se conservaron valores anteriores:", ", ".join(used_prev))
        return 0

    OUT.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Escrito {OUT.relative_to(ROOT)}")
    for it in items:
        print(f"  {it['label']} ({it['fecha_corta']}) {it['valor']} — {it['fuente']}")
    if used_prev:
        print("Se conservaron valores anteriores:", ", ".join(used_prev))
    if errors:
        print("Avisos:")
        for err in errors:
            print(" -", err)
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())

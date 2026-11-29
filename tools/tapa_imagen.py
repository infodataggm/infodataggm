#!/usr/bin/env python3
"""Genera un PNG limpio de la tapa (#portada) de https://infodataggm.ar.

Se corre en la rutina diaria (caja), no en el cron de Render: el runtime
Python de Render no trae Chromium y el plan starter es demasiado chico
para Playwright. El PNG se commitea en data/tapa_hoy.png para que el
cron lo lea del repo.

Uso:
  python tools/tapa_imagen.py
  python tools/tapa_imagen.py --url https://infodataggm.ar --out data/tapa_hoy.png
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_URL = "https://infodataggm.ar"
DEFAULT_OUT = REPO_ROOT / "data" / "tapa_hoy.png"
SELECTOR = "#portada"
VIEWPORT_W = 1280
VIEWPORT_H = 2400
DEVICE_SCALE = 2  # ~1480 px de ancho útil (la tapa en escritorio mide ~740 px)
PAD_CSS = 16
HIDE_SELECTORS = (".nav", ".ad-leader", "#aviso-prototype", ".prototipo")


def _log(msg: str) -> None:
    print(msg, flush=True)


def generar(url: str, out: Path, selector: str = SELECTOR) -> Path:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise SystemExit(
            "Falta Playwright. En la caja: "
            "pip install playwright  (usar Chrome del sistema, channel=chrome)."
        ) from exc

    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(
                channel="chrome",
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
        except Exception:
            browser = p.chromium.launch(
                executable_path="/usr/bin/google-chrome",
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
        context = browser.new_context(
            viewport={"width": VIEWPORT_W, "height": VIEWPORT_H},
            device_scale_factor=DEVICE_SCALE,
            locale="es-AR",
            color_scheme="light",
        )
        page = context.new_page()
        page.goto(url, wait_until="networkidle", timeout=60000)
        page.wait_for_selector(selector, timeout=30000)

        page.evaluate(
            """(sels) => {
              for (const sel of sels) {
                document.querySelectorAll(sel).forEach((el) => {
                  el.style.setProperty("display", "none", "important");
                });
              }
            }""",
            list(HIDE_SELECTORS),
        )

        page.evaluate(
            """(sel) => {
              const root = document.querySelector(sel);
              if (!root) return Promise.reject(new Error("no está " + sel));
              const imgs = [...root.querySelectorAll("img")];
              return Promise.all([
                document.fonts.ready,
                ...imgs.map((img) => {
                  if (img.complete && img.naturalWidth) return Promise.resolve();
                  return new Promise((resolve) => {
                    img.addEventListener("load", resolve, { once: true });
                    img.addEventListener("error", resolve, { once: true });
                  });
                }),
              ]);
            }""",
            selector,
        )
        # Un instante para que terminen layout y decodificado de imágenes
        page.wait_for_timeout(400)

        loc = page.locator(selector)
        loc.scroll_into_view_if_needed()
        box = loc.bounding_box()
        if not box or box["width"] < 200 or box["height"] < 200:
            raise SystemExit(f"La tapa no tiene un tamaño usable: {box}")

        # Recorte con margen para incluir la sombra de la tapa
        x = max(0, box["x"] - PAD_CSS)
        y = max(0, box["y"] - PAD_CSS)
        w = box["width"] + (box["x"] - x) + PAD_CSS
        h = box["height"] + (box["y"] - y) + PAD_CSS
        page.screenshot(
            path=str(out),
            type="png",
            clip={"x": x, "y": y, "width": w, "height": h},
        )
        browser.close()

    size = out.stat().st_size
    if size < 10_000:
        raise SystemExit(f"El PNG quedó demasiado chico ({size} bytes): {out}")
    if size > 4_800_000:
        raise SystemExit(f"El PNG supera el límite de X para imágenes (~5 MB): {out}")
    _log(f"Tapa: {out} ({size} bytes)")
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Captura la tapa de InfoDataGGM a PNG")
    p.add_argument("--url", default=DEFAULT_URL, help="Página a capturar")
    p.add_argument("--out", default=str(DEFAULT_OUT), help="Ruta del PNG")
    p.add_argument("--selector", default=SELECTOR, help="Selector CSS de la tapa")
    args = p.parse_args(argv)
    generar(args.url, Path(args.out), args.selector)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

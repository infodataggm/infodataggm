#!/usr/bin/env python3
"""Publica en X (@infodataggm) el siguiente ítem pendiente de data/cola_x.json.

Uso:
  python tools/publicar_x.py --dry-run
  python tools/publicar_x.py              # publica solo si PUBLICAR=1
  python tools/publicar_x.py encolar --slug SLUG [--text TEXTO]
  python tools/publicar_x.py encolar-tapa [--image data/tapa_hoy.png] [--commit]

Variables de entorno (nunca se imprimen):
  X_API_KEY, X_API_SECRET, X_ACCESS_TOKEN, X_ACCESS_SECRET
  PUBLICAR=0|1   (por defecto 0: no publica)
  GH_TOKEN o GITHUB_TOKEN  (para leer y commitear data/cola_x.json en main)
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

REPO_ROOT = Path(__file__).resolve().parents[1]
COLA_REL = "data/cola_x.json"
COLA_LOCAL = REPO_ROOT / COLA_REL
TZ = ZoneInfo("America/Argentina/Buenos_Aires")
GH_REPO = os.environ.get("COLA_X_REPO", "infodataggm/infodataggm")
GH_BRANCH = os.environ.get("COLA_X_BRANCH", "main")
MIN_INTERVAL = timedelta(minutes=20)
WINDOW_START = (8, 0)
WINDOW_END = (23, 0)
NOTE_URL = "https://infodataggm.ar/notas/{slug}.html"
NOTE_FOOTER = "\n\nLa nota en InfoDataGGM 👇\n"
SITE_URL = "https://infodataggm.ar"
TAPA_IMAGE_REL = "data/tapa_hoy.png"
USERS_ME = "https://api.x.com/2/users/me"
TWEETS = "https://api.x.com/2/tweets"
MEDIA_UPLOAD = "https://upload.twitter.com/1.1/media/upload.json"
GH_API = "https://api.github.com"
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)


def _log(msg: str) -> None:
    print(msg, flush=True)


def _redact(text: str) -> str:
    for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET", "GH_TOKEN", "GITHUB_TOKEN"):
        v = os.environ.get(k) or ""
        if v and v in text:
            text = text.replace(v, "[redacted]")
    return text


def publicar_habilitado() -> bool:
    v = (os.environ.get("PUBLICAR") or "0").strip().lower()
    return v in {"1", "true", "yes", "si", "sí"}


def en_ventana(now: datetime | None = None) -> bool:
    from datetime import time as dtime
    now = now or datetime.now(TZ)
    return dtime(*WINDOW_START) <= now.time() <= dtime(*WINDOW_END)


def _oauth():
    for k in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET"):
        if not os.environ.get(k):
            raise SystemExit(f"Falta la variable de entorno {k}")
    from requests_oauthlib import OAuth1Session
    return OAuth1Session(
        os.environ["X_API_KEY"],
        client_secret=os.environ["X_API_SECRET"],
        resource_owner_key=os.environ["X_ACCESS_TOKEN"],
        resource_owner_secret=os.environ["X_ACCESS_SECRET"],
    )


def _gh_token() -> str | None:
    return os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or None


def _gh_headers() -> dict:
    token = _gh_token()
    if not token:
        raise SystemExit("Falta GH_TOKEN o GITHUB_TOKEN para sincronizar la cola")
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "infodataggm-publicar-x",
    }


def x_len(text: str) -> int:
    return len(re.sub(r"https?://\S+", "x" * 23, text))


def armar_texto(slug: str, cuerpo: str) -> str:
    cuerpo = cuerpo.strip()
    if "infodataggm.ar/notas/" in cuerpo:
        return cuerpo
    return cuerpo + NOTE_FOOTER + NOTE_URL.format(slug=slug)


def fecha_larga(d: datetime) -> str:
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]} de {d.year}"


def texto_tapa(d: datetime) -> str:
    text = f"La tapa de hoy de InfoDataGGM 📰 {fecha_larga(d)}\n\n{SITE_URL}"
    if x_len(text) > 280:
        raise SystemExit(f"El texto de la tapa supera 280 caracteres (peso X: {x_len(text)})")
    return text


def _fetch_github_file(rel: str) -> Path:
    import requests
    import tempfile

    url = f"{GH_API}/repos/{GH_REPO}/contents/{rel}"
    headers = dict(_gh_headers())
    headers["Accept"] = "application/vnd.github.raw"
    r = requests.get(url, headers=headers, params={"ref": GH_BRANCH}, timeout=60)
    if r.status_code != 200:
        raise SystemExit(_redact(f"No pude leer {rel} en GitHub: {r.status_code} {r.text[:300]}"))
    dest = Path(tempfile.mkdtemp(prefix="infodataggm-media-")) / Path(rel).name
    dest.write_bytes(r.content)
    return dest


def resolver_imagen(item: dict) -> Path | None:
    rel = (item.get("image") or item.get("imagen") or "").strip().lstrip("/")
    if not rel:
        return None
    on_render = os.environ.get("RENDER") == "true"
    local = REPO_ROOT / rel
    token = _gh_token()
    # En Render la cola se lee de main: la imagen también, para no usar
    # un tapa_hoy.png de un deploy anterior.
    if on_render and token:
        return _fetch_github_file(rel)
    if local.is_file():
        return local
    if token:
        return _fetch_github_file(rel)
    raise SystemExit(f"No está la imagen {rel}")


def subir_media(session, path: Path) -> str:
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    with path.open("rb") as fh:
        r = session.post(
            MEDIA_UPLOAD,
            files={"media": (path.name, fh, mime)},
            timeout=60,
        )
    if r.status_code not in (200, 201):
        raise SystemExit(_redact(f"POST media/upload falló: {r.status_code} {r.text[:400]}"))
    data = r.json() or {}
    media_id = data.get("media_id_string") or (str(data["media_id"]) if data.get("media_id") else None)
    if not media_id:
        raise SystemExit(_redact(f"La API de media no devolvió id: {r.text[:400]}"))
    return str(media_id)


def _al_frente_pendiente(items: list, item: dict) -> None:
    items[:] = [it for it in items if it is not item]
    idx = next((i for i, it in enumerate(items) if it.get("status") == "pending"), len(items))
    items.insert(idx, item)


def siguiente_pendiente(cola: dict) -> dict | None:
    for item in cola.get("items") or []:
        if item.get("status") == "pending":
            return item
    return None


def _load_local() -> dict:
    if not COLA_LOCAL.exists():
        raise SystemExit(f"No está el archivo de cola: {COLA_LOCAL}")
    return json.loads(COLA_LOCAL.read_text(encoding="utf-8"))


def fetch_cola() -> tuple[dict, str | None]:
    """Lee la cola. En Render (o con GH_TOKEN) usa el archivo en main; si no, el local."""
    token = _gh_token()
    on_render = os.environ.get("RENDER") == "true"
    if token and on_render:
        import requests
        url = f"{GH_API}/repos/{GH_REPO}/contents/{COLA_REL}"
        r = requests.get(url, headers=_gh_headers(), params={"ref": GH_BRANCH}, timeout=30)
        if r.status_code != 200:
            raise SystemExit(_redact(f"No pude leer {COLA_REL} en GitHub: {r.status_code} {r.text[:300]}"))
        data = r.json()
        content = base64.b64decode(data["content"]).decode("utf-8")
        return json.loads(content), data.get("sha")
    return _load_local(), None


def save_cola_local(cola: dict) -> None:
    COLA_LOCAL.parent.mkdir(parents=True, exist_ok=True)
    COLA_LOCAL.write_text(json.dumps(cola, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _gh_file_sha(rel: str) -> str | None:
    import requests
    url = f"{GH_API}/repos/{GH_REPO}/contents/{rel}"
    r = requests.get(url, headers=_gh_headers(), params={"ref": GH_BRANCH}, timeout=30)
    if r.status_code == 200:
        return r.json().get("sha")
    if r.status_code == 404:
        return None
    raise SystemExit(_redact(f"No pude leer SHA de {rel}: {r.status_code} {r.text[:300]}"))


def commit_cola(cola: dict, sha: str | None, mensaje: str) -> str | None:
    token = _gh_token()
    if not token:
        save_cola_local(cola)
        return None
    import requests
    if not sha:
        sha = _gh_file_sha(COLA_REL)
    body = {
        "message": mensaje,
        "content": base64.b64encode(
            (json.dumps(cola, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        ).decode("ascii"),
        "branch": GH_BRANCH,
    }
    if sha:
        body["sha"] = sha
    url = f"{GH_API}/repos/{GH_REPO}/contents/{COLA_REL}"
    r = requests.put(url, headers=_gh_headers(), json=body, timeout=30)
    if r.status_code in (200, 201):
        save_cola_local(cola)
        return r.json().get("commit", {}).get("sha")
    raise SystemExit(_redact(f"No pude guardar la cola en GitHub: {r.status_code} {r.text[:300]}"))


def cooldown_ok(cola: dict, now: datetime) -> tuple[bool, str]:
    raw = cola.get("last_posted_at")
    if not raw:
        return True, ""
    try:
        last = datetime.fromisoformat(raw)
        if last.tzinfo is None:
            last = last.replace(tzinfo=TZ)
    except ValueError:
        return True, ""
    delta = now - last.astimezone(TZ)
    if delta < MIN_INTERVAL:
        queda = MIN_INTERVAL - delta
        mins = int(queda.total_seconds() // 60) + 1
        return False, f"Faltan ~{mins} min desde la última publicación."
    return True, ""


def encolar(slug: str, text: str | None = None, status: str = "pending") -> dict:
    slug = slug.removesuffix(".html").strip()
    if not slug:
        raise SystemExit("Falta --slug")
    text = armar_texto(slug, text or slug)
    if x_len(text) > 280:
        raise SystemExit(f"El texto supera 280 caracteres (peso X: {x_len(text)})")
    cola, sha = fetch_cola()
    items = cola.setdefault("items", [])
    for item in items:
        if item.get("slug") == slug:
            if item.get("status") == "posted":
                _log(f"Ya está publicada: {slug} ({item.get('posted_id')}). No se reencola.")
                return item
            item["text"] = text
            item["status"] = status
            if status == "pending":
                item["posted_id"] = None
                item["posted_at"] = None
            save_cola_local(cola)
            _log(f"Actualizado en la cola: {slug}")
            return item
    item = {"slug": slug, "text": text, "status": status, "posted_id": None, "posted_at": None}
    items.append(item)
    save_cola_local(cola)
    _log(f"Encolado: {slug}")
    return item


def encolar_si_pedido(slug: str, text: str | None = None) -> dict | None:
    """Lo puede llamar tools/nota.py al publicar una nota. Solo encola si ENCOLAR_X=1."""
    if (os.environ.get("ENCOLAR_X") or "").strip() not in {"1", "true", "yes", "si", "sí"}:
        return None
    return encolar(slug, text)


def encolar_tapa(image: str = TAPA_IMAGE_REL, cuando: datetime | None = None, commit: bool = False) -> dict:
    """Encola la tapa del día como primer pendiente. Idempotente: una por día."""
    cuando = cuando or datetime.now(TZ)
    slug = f"tapa-{cuando:%Y-%m-%d}"
    text = texto_tapa(cuando)
    image = (image or TAPA_IMAGE_REL).strip()
    cola, sha = fetch_cola()
    items = cola.setdefault("items", [])
    existente = next((it for it in items if it.get("slug") == slug), None)
    if existente and existente.get("status") == "posted":
        _log(f"La tapa de {cuando:%Y-%m-%d} ya está publicada ({existente.get('posted_id')}). No se reencola.")
        return existente
    if existente:
        existente["text"] = text
        existente["image"] = image
        existente["tipo"] = "tapa"
        existente["status"] = "pending"
        existente["posted_id"] = None
        existente["posted_at"] = None
        item = existente
        _log(f"Actualizada en la cola: {slug}")
    else:
        item = {
            "slug": slug,
            "text": text,
            "status": "pending",
            "posted_id": None,
            "posted_at": None,
            "image": image,
            "tipo": "tapa",
        }
        _log(f"Encolada la tapa: {slug}")
    _al_frente_pendiente(items, item)
    if commit:
        commit_cola(cola, sha, f"Encola la tapa de X del {cuando:%Y-%m-%d}")
    else:
        save_cola_local(cola)
    return item

def verificar_usuario() -> dict:
    s = _oauth()
    r = s.get(USERS_ME, params={"user.fields": "username,name,id"}, timeout=30)
    if r.status_code != 200:
        raise SystemExit(_redact(f"users/me falló: {r.status_code} {r.text[:400]}"))
    data = (r.json() or {}).get("data") or {}
    username = (data.get("username") or "").lower()
    if username != "infodataggm":
        raise SystemExit(f"El token no es de @infodataggm (username={data.get('username')!r}). No publico.")
    return data


def publicar(item: dict) -> dict:
    s = _oauth()
    payload: dict = {"text": item["text"]}
    imagen = resolver_imagen(item)
    if imagen:
        _log(f"Subiendo imagen: {imagen.name} ({imagen.stat().st_size} bytes)")
        media_id = subir_media(s, imagen)
        payload["media"] = {"media_ids": [media_id]}
    r = s.post(TWEETS, json=payload, timeout=30)
    body = r.text
    if r.status_code not in (200, 201):
        hint = ""
        if r.status_code == 403 and "oauth1-permissions" in body:
            hint = (
                " La app de X no tiene permiso de escritura OAuth 1.0a. "
                "En el Developer Portal hay que poner User authentication en Read and Write "
                "y regenerar el Access Token y el Access Token Secret."
            )
        raise SystemExit(_redact(f"POST /2/tweets falló: {r.status_code} {body[:400]}{hint}"))
    data = (r.json() or {}).get("data") or {}
    if not data.get("id"):
        raise SystemExit(_redact(f"La API no devolvió id: {body[:400]}"))
    return data


def cmd_run(dry_run: bool) -> int:
    now = datetime.now(TZ)
    cola, sha = fetch_cola()
    item = siguiente_pendiente(cola)
    if item is None:
        _log("No hay ítems pendientes en la cola.")
        return 0
    _log(f"Siguiente: {item['slug']}")
    _log("--- texto ---")
    _log(item["text"])
    _log("-------------")
    _log(f"Peso estimado: {x_len(item['text'])} / 280")
    if item.get("image") or item.get("imagen"):
        try:
            img = resolver_imagen(item)
            _log(f"Imagen: {item.get('image') or item.get('imagen')} ({img.stat().st_size} bytes)")
        except SystemExit as exc:
            _log(f"Imagen: {exc}")

    if dry_run or not publicar_habilitado():
        motivo = "--dry-run" if dry_run else "PUBLICAR=0 (no se publica hasta habilitarlo)"
        _log(f"Dry run ({motivo}). No se envió nada a X.")
        needed = ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")
        if all(os.environ.get(k) for k in needed):
            me = verificar_usuario()
            _log(f"Auth OK: @{me.get('username')} (id {me.get('id')})")
        else:
            _log("Auth omitida: faltan las claves de X en el entorno.")
        return 0

    if not en_ventana(now):
        _log(f"Fuera de la ventana 08:00–23:00 AR (ahora {now.strftime('%H:%M %Z')}). No se publica.")
        return 0

    ok, why = cooldown_ok(cola, now)
    if not ok:
        _log(why)
        return 0

    verificar_usuario()
    data = publicar(item)
    posted_at = now.isoformat(timespec="seconds")
    item["status"] = "posted"
    item["posted_id"] = data["id"]
    item["posted_at"] = posted_at
    cola["last_posted_at"] = posted_at
    mensaje = f"Actualiza la cola de X tras publicar {item['slug']}"
    commit_sha = commit_cola(cola, sha, mensaje)
    _log(f"Publicado: https://x.com/infodataggm/status/{data['id']}")
    if commit_sha:
        _log(f"Cola actualizada en main ({commit_sha[:12]})")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Publicador de X para @infodataggm")
    p.add_argument("--dry-run", action="store_true", help="Muestra el siguiente post y no publica")
    sub = p.add_subparsers(dest="cmd")
    pe = sub.add_parser("encolar", help="Suma o actualiza una nota en la cola (sin publicar)")
    pe.add_argument("--slug", required=True)
    pe.add_argument("--text", default=None, help="Cuerpo; si falta, hay que pasarlo o se usa el slug")
    pt = sub.add_parser("encolar-tapa", help="Encola la tapa del día como primer pendiente (idempotente)")
    pt.add_argument("--image", default=TAPA_IMAGE_REL, help="Ruta relativa de la imagen en el repo")
    pt.add_argument("--commit", action="store_true", help="Guarda la cola en GitHub si hay GH_TOKEN")
    args = p.parse_args(argv)
    if args.cmd == "encolar":
        if not args.text:
            raise SystemExit("Pasá --text con el cuerpo del post (una frase). El script agrega la URL si no está.")
        encolar(args.slug, args.text)
        return 0
    if args.cmd == "encolar-tapa":
        encolar_tapa(image=args.image, commit=args.commit)
        return 0
    return cmd_run(dry_run=args.dry_run)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as exc:
        print(_redact(f"Error: {exc}"), file=sys.stderr)
        sys.exit(1)

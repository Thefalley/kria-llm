"""Valida la web localmente. Solo --deploy conecta con Cloudflare."""

import argparse
import base64
from contextlib import closing
import hashlib
from http.client import HTTPException, HTTPSConnection
import json
import os
from pathlib import Path
import re
import secrets
import sys

TMP = Path(__file__).resolve().parents[1] / "tmp"
SCRIPT = "fpga-conference-txokofoto"
HOST = "fpga-conference.txokofoto.com"
CONFIG = {
    "html_handling": "auto-trailing-slash", "not_found_handling": "404-page",
    "_headers": """/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=()
/slides/*
  Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'
/Mediciones-Kria.csv
  Content-Disposition: attachment; filename="Mediciones-Kria.csv"
""",
}
# Avoid platform-specific MIME associations from the Windows registry.
MIME = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".woff2": "font/woff2",
    ".svg": "image/svg+xml", ".jpg": "image/jpeg", ".mp4": "video/mp4",
    ".csv": "text/csv; charset=utf-8", ".txt": "text/plain; charset=utf-8",
}


def collect():
    root = (TMP / "conference").resolve()
    source = json.loads((TMP / "conference-manifest.json").read_bytes())
    if not isinstance(source, dict) or "/index.html" not in source:
        raise ValueError("El manifiesto debe incluir /index.html.")
    manifest, files = {}, {}
    for route, expected in source.items():
        parts = route.split("/")
        if (parts[0] or any(p in {"", ".", ".."} for p in parts[1:])
                or any(c in route for c in "\\:?#\0")):
            raise ValueError("Ruta no válida en el manifiesto.")
        path = root.joinpath(*parts[1:]).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Un archivo queda fuera de tmp/conference.")
        data = path.read_bytes()
        digest = hashlib.sha256(data + path.suffix.encode("utf-8")).hexdigest()[:32]
        entry = {"hash": digest, "size": len(data)}
        if expected != entry:
            raise ValueError(f"El archivo {route} no coincide con el manifiesto.")
        manifest[route] = entry
        files[digest] = (MIME.get(path.suffix.lower(), "application/octet-stream"), data)
    return manifest, files


def multipart(parts):
    boundary = secrets.token_hex(24)
    body = bytearray()
    for name, mime, data in parts:
        filename = "" if name == "metadata" else f'; filename="{name}"'
        body.extend((
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"{filename}\r\n'
            f"Content-Type: {mime}\r\n\r\n"
        ).encode("ascii"))
        body.extend(data)
        body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode("ascii"))
    return f"multipart/form-data; boundary={boundary}", body


def request(method, path, token, content_type="application/json", body=None):
    if not isinstance(token, str) or not re.fullmatch(r"[!-~]+", token):
        raise RuntimeError("Falta un token válido para la operación.")
    headers = {"Authorization": f"Bearer {token}", "Content-Type": content_type}
    try:
        with closing(HTTPSConnection("api.cloudflare.com", timeout=120)) as conn:
            conn.request(method, "/client/v4/accounts/" + path, body, headers)
            response = conn.getresponse()
            if not 200 <= response.status < 300:
                raise RuntimeError(f"Cloudflare rechazó {method} (HTTP {response.status}).")
            payload = json.loads(response.read())
    except (OSError, HTTPException, ValueError):
        raise RuntimeError(f"Error de conexión o respuesta no válida en {method}.") from None
    if not isinstance(payload, dict) or payload.get("success") is not True:
        raise RuntimeError(f"Cloudflare no confirmó la operación {method}.")
    return payload.get("result")


def deploy(manifest, files):
    account = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
    token = os.environ.get("CLOUDFLARE_API_TOKEN", "")
    if not re.fullmatch(r"[a-fA-F0-9]{32}", account) or not token:
        raise RuntimeError("Revisa CLOUDFLARE_ACCOUNT_ID y CLOUDFLARE_API_TOKEN.")
    workers = f"{account}/workers"
    script = f"{workers}/scripts/{SCRIPT}"
    domains = request("GET", f"{workers}/domains", token)
    if not isinstance(domains, list) or not any(
        isinstance(d, dict) and d.get("hostname") == HOST and d.get("service") == SCRIPT
        and d.get("environment", "production") == "production" and d.get("enabled", True)
        for d in domains
    ):
        raise RuntimeError(f"No se confirmó el vínculo de {HOST} con {SCRIPT}.")

    session = request("POST", f"{script}/assets-upload-session", token,
                      body=json.dumps({"manifest": manifest}).encode())
    if not isinstance(session, dict) or not isinstance(session.get("buckets"), list):
        raise RuntimeError("Sesión de subida no válida.")
    buckets = session["buckets"]
    for bucket in buckets:
        if not isinstance(bucket, list) or not bucket or not all(
            isinstance(key, str) and key in files for key in bucket
        ):
            raise RuntimeError("Lote de archivos no válido o ajeno al manifiesto.")

    jwt = session.get("jwt")
    completion = jwt if not buckets else None
    for bucket in buckets:
        parts = ((key, files[key][0], base64.b64encode(files[key][1])) for key in bucket)
        result = request("POST", f"{workers}/assets/upload?base64=true", jwt, *multipart(parts))
        completion = result.get("jwt") if isinstance(result, dict) else None
    if not isinstance(completion, str) or not completion:
        raise RuntimeError("Falta la confirmación de los archivos. Publicación cancelada.")
    metadata = json.dumps({"assets": {"jwt": completion, "config": CONFIG}}).encode()
    request("PUT", script, token, *multipart([("metadata", "application/json", metadata)]))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--deploy", action="store_true", help=f"Publicar en {HOST}.")
    args = parser.parse_args()
    try:
        manifest, files = collect()
        total = sum(entry["size"] for entry in manifest.values())
        print(f"{HOST} · {len(manifest)} rutas · {len(files)} archivos únicos · {total:,} bytes")
        if args.deploy:
            deploy(manifest, files)
            print(f"Publicado en https://{HOST}/")
        else:
            print("Simulación local completada. Usa --deploy para publicar.")
    except (ValueError, OSError, RuntimeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

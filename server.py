#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Servidor local ligero para el visor de eventos naturales en Peru.
- Sirve los archivos estaticos (index.html y data/*.geojson) en 127.0.0.1:8765.
- Ejecuta fetch_events.py automaticamente cada N minutos en segundo plano.
- Expone POST /api/refresh para actualizar manualmente desde el visor.
"""

from __future__ import annotations

import argparse
import functools
import json
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
FETCH_SCRIPT = BASE_DIR / "fetch_events.py"
RESUMEN_PATH = BASE_DIR / "data" / "resumen.json"

refresh_lock = threading.Lock()
state = {
    "running": False,
    "last_exit": None,
    "last_run_utc": None,
    "interval_min": 10,
}


def run_fetch(hours: int = 24) -> dict:
    if not refresh_lock.acquire(blocking=False):
        return {"ok": False, "message": "Actualizacion ya en curso"}
    try:
        state["running"] = True
        print(f"[server] Ejecutando actualizacion ({hours}h)...", flush=True)
        proc = subprocess.run(
            [sys.executable, str(FETCH_SCRIPT), "--hours", str(hours)],
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            timeout=120,
        )
        state["last_exit"] = proc.returncode
        state["last_run_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if proc.stdout:
            print(proc.stdout.strip(), flush=True)
        if proc.stderr:
            print(proc.stderr.strip(), flush=True)
        resumen = {}
        if RESUMEN_PATH.exists():
            resumen = json.loads(RESUMEN_PATH.read_text(encoding="utf-8"))
        return {"ok": proc.returncode == 0, "resumen": resumen}
    except Exception as exc:
        print(f"[server] Error en actualizacion: {exc}", flush=True)
        return {"ok": False, "message": str(exc)}
    finally:
        state["running"] = False
        refresh_lock.release()


def scheduler_loop(interval_min: int, hours: int) -> None:
    interval_sec = max(60, interval_min * 60)
    # Si no existe resumen o es mas viejo que el intervalo, actualizar al iniciar
    should_run_now = True
    if RESUMEN_PATH.exists():
        try:
            age = time.time() - RESUMEN_PATH.stat().st_mtime
            if age < interval_sec:
                should_run_now = False
        except OSError:
            pass
    if should_run_now:
        run_fetch(hours=hours)
    while True:
        time.sleep(interval_sec)
        run_fetch(hours=hours)


class AppHandler(SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        if self.path.startswith("/data/") or self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send_json(self, payload: dict, status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path.split("?")[0] == "/api/status":
            self._send_json(state)
            return
        super().do_GET()

    def do_POST(self) -> None:
        if self.path.split("?")[0] == "/api/refresh":
            result = run_fetch(hours=24)
            self._send_json(result, status=200 if result.get("ok") else 409)
            return
        self.send_error(404, "Endpoint no encontrado")


def main() -> None:
    parser = argparse.ArgumentParser(description="Servidor local del mapa de eventos naturales.")
    parser.add_argument("--host", default="127.0.0.1", help="Host de escucha (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Puerto (default: 8765)")
    parser.add_argument("--interval", type=int, default=10, help="Intervalo de auto-actualizacion en minutos (default: 10)")
    parser.add_argument("--hours", type=int, default=24, help="Ventana en horas (default: 24)")
    parser.add_argument("--no-browser", action="store_true", help="No abrir el navegador automaticamente")
    args = parser.parse_args()

    state["interval_min"] = args.interval
    worker = threading.Thread(target=scheduler_loop, args=(args.interval, args.hours), daemon=True)
    worker.start()

    handler = functools.partial(AppHandler, directory=str(BASE_DIR))
    httpd = ThreadingHTTPServer((args.host, args.port), handler)
    url = f"http://{args.host}:{args.port}"
    print(f"[server] Visor disponible en {url} (auto-actualizacion cada {args.interval} min)", flush=True)
    print("[server] Presiona Ctrl+C para detener.", flush=True)

    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[server] Detenido.", flush=True)
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()

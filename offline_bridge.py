#!/usr/bin/env python3
"""
Single Hand DJ - Local Offline MP3 Bridge
Runs locally on http://127.0.0.1:8765 so PC Mode can:
  1. Scan an offline MP3 folder and match tracks by [videoId] or title
  2. Download YouTube tracks to MP3 via yt-dlp + ffmpeg
  3. Stream local MP3 files to Deck A/B with Range support
"""

import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HOST = "127.0.0.1"
CLI_ARGS = sys.argv[1:]
CLI_LOCAL_APP = "--local-app" in CLI_ARGS
CLI_NO_OPEN = "--no-open" in CLI_ARGS
_port_arg = next((a for a in CLI_ARGS if a.isdigit()), None)
PORT = int(os.environ.get("SHDJ_BRIDGE_PORT", _port_arg or 8765))
AUDIO_EXTS = {".mp3", ".m4a", ".opus", ".wav", ".ogg", ".aac"}
YT_ID_RE = re.compile(r"\[([A-Za-z0-9_-]{11})\]")
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(SCRIPT_DIR, "bridge_config.json")
LOCAL_INDEX_FILE = os.path.join(SCRIPT_DIR, "index.html")
LOCAL_KEYS_FILE = os.path.join(SCRIPT_DIR, "keys.js")
DEFAULT_APP_URLS = [
    "https://yiannisps-svg.github.io/yt-mp3-dj/index.html",
    "https://raw.githubusercontent.com/yiannisps-svg/yt-mp3-dj/main/index.html",
]


def load_bridge_config() -> dict:
    defaults = {
        "serveLocalApp": False,
        "localAppOpenBrowser": True,
        "localAppUrl": DEFAULT_APP_URLS[0],
    }
    try:
        if os.path.isfile(CONFIG_FILE):
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    merged = dict(defaults)
                    merged.update(data)
                    return merged
    except Exception:
        pass
    return defaults


def save_bridge_config(cfg: dict):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def is_local_app_enabled() -> bool:
    if CLI_LOCAL_APP:
        return True
    return bool(load_bridge_config().get("serveLocalApp", False))


def sync_local_app_files():
    cfg = load_bridge_config()
    custom_url = str(cfg.get("localAppUrl") or "").strip()
    urls = [custom_url] if custom_url else []
    for u in DEFAULT_APP_URLS:
        if u not in urls:
            urls.append(u)

    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SingleHandDJ-Bridge/1.2"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status != 200:
                    continue
                raw = resp.read()
                text_head = raw[:512].decode("utf-8", errors="ignore").lower()
                if "<html" not in text_head and "<!doctype" not in text_head:
                    continue
                tmp_path = LOCAL_INDEX_FILE + ".tmp"
                with open(tmp_path, "wb") as f:
                    f.write(raw)
                os.replace(tmp_path, LOCAL_INDEX_FILE)
                print(f"[Bridge] Synced local index.html from {url}", flush=True)
                # Optional keys.js beside index.html
                if url.endswith("/index.html"):
                    keys_url = url[:-10] + "keys.js"
                    try:
                        kreq = urllib.request.Request(keys_url, headers={"User-Agent": "SingleHandDJ-Bridge/1.2"})
                        with urllib.request.urlopen(kreq, timeout=5) as kresp:
                            if kresp.status == 200:
                                kraw = kresp.read()
                                ktmp = LOCAL_KEYS_FILE + ".tmp"
                                with open(ktmp, "wb") as kf:
                                    kf.write(kraw)
                                os.replace(ktmp, LOCAL_KEYS_FILE)
                    except Exception:
                        pass
                return True
        except Exception:
            continue
    print("[Bridge] Local index.html sync skipped (offline or unreachable) — using cached copy if available.", flush=True)
    return False


def run_ytdlp_update():
    cfg = load_bridge_config()
    yt_dlp = str(cfg.get("ytDlpPath") or "yt-dlp").strip()
    if not yt_dlp:
        yt_dlp = "yt-dlp"
    try:
        print(f"[Bridge] Checking yt-dlp update ({yt_dlp} -U)...", flush=True)
        proc = subprocess.run(
            [yt_dlp, "-U"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
        )
        out = (proc.stdout or proc.stderr or "").strip().splitlines()
        summary = out[-1] if out else f"exit={proc.returncode}"
        print(f"[Bridge] yt-dlp -U: {summary}", flush=True)
    except FileNotFoundError:
        print(f"[Bridge] yt-dlp update skipped (not found: {yt_dlp})", flush=True)
    except Exception as exc:
        print(f"[Bridge] yt-dlp update error: {exc}", flush=True)


def start_daily_ytdlp_updater():
    def _loop():
        while True:
            run_ytdlp_update()
            time.sleep(86400)  # 24 hours

    t = threading.Thread(target=_loop, daemon=True)
    t.start()


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', " ", str(name or "Track")).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:120].strip() or "Track"


def normalize_title(name: str) -> str:
    s = re.sub(r"\.[a-z0-9]{2,5}$", "", str(name or ""), flags=re.I)
    s = YT_ID_RE.sub("", s)
    s = re.sub(r"[^0-9a-zA-Z\u0370-\u03FF\u1F00-\u1FFF]+", " ", s).lower().strip()
    return re.sub(r"\s+", " ", s)


def scan_folder(folder: str):
    if not folder or not os.path.isdir(folder):
        return []
    items = []
    for entry in sorted(os.listdir(folder)):
        full = os.path.join(folder, entry)
        if not os.path.isfile(full):
            continue
        ext = os.path.splitext(entry)[1].lower()
        if ext not in AUDIO_EXTS:
            continue
        m = YT_ID_RE.search(entry)
        items.append({
            "name": entry,
            "videoId": m.group(1) if m else "",
            "normTitle": normalize_title(entry),
            "size": os.path.getsize(full),
        })
    return items


class BridgeHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[Bridge] {self.address_string()} - {fmt % args}", flush=True)

    def _send_cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send_json(self, code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self._send_cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors()
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            if not is_local_app_enabled():
                self._send_json(403, {
                    "ok": False,
                    "error": "Local app serving is disabled. Set serveLocalApp=true in bridge_config.json or pass --local-app.",
                })
                return
            if not os.path.isfile(LOCAL_INDEX_FILE):
                self._send_json(404, {"ok": False, "error": "Local index.html not found yet."})
                return
            with open(LOCAL_INDEX_FILE, "rb") as f:
                body = f.read()
            self.send_response(200)
            self._send_cors()
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == "/keys.js":
            if is_local_app_enabled() and os.path.isfile(LOCAL_KEYS_FILE):
                with open(LOCAL_KEYS_FILE, "rb") as f:
                    body = f.read()
            else:
                body = b"// no local keys.js\n"
            self.send_response(200)
            self._send_cors()
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == "/ping":
            self._send_json(200, {
                "ok": True,
                "version": "1.2",
                "localApp": is_local_app_enabled(),
                "cwd": os.getcwd(),
            })
            return

        if parsed.path == "/file":
            qs = parse_qs(parsed.query)
            folder = (qs.get("folder") or [""])[0]
            name = os.path.basename((qs.get("name") or [""])[0])
            if not folder or not name:
                self._send_json(400, {"ok": False, "error": "Missing folder or name"})
                return
            full = os.path.abspath(os.path.join(folder, name))
            folder_abs = os.path.abspath(folder)
            if not full.startswith(folder_abs + os.sep) or not os.path.isfile(full):
                self._send_json(404, {"ok": False, "error": "File not found"})
                return

            file_size = os.path.getsize(full)
            ctype = mimetypes.guess_type(full)[0] or "audio/mpeg"
            range_hdr = self.headers.get("Range")
            start = 0
            end = file_size - 1
            status = 200
            if range_hdr and range_hdr.startswith("bytes="):
                spec = range_hdr.replace("bytes=", "", 1).split(",")[0].strip()
                parts = spec.split("-")
                if parts[0]:
                    start = max(0, int(parts[0]))
                if len(parts) > 1 and parts[1]:
                    end = min(file_size - 1, int(parts[1]))
                if start <= end < file_size:
                    status = 206
                else:
                    start, end = 0, file_size - 1

            length = end - start + 1
            self.send_response(status)
            self._send_cors()
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
            self.end_headers()

            with open(full, "rb") as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = f.read(min(65536, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            return

        self._send_json(404, {"ok": False, "error": "Unknown endpoint"})

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            data = self._read_json()
        except Exception as exc:
            self._send_json(400, {"ok": False, "error": f"Invalid JSON: {exc}"})
            return

        if parsed.path == "/scan":
            folder = str(data.get("folder") or "").strip()
            yt_dlp = str(data.get("ytDlpPath") or "").strip()
            if yt_dlp:
                cfg = load_bridge_config()
                if cfg.get("ytDlpPath") != yt_dlp:
                    cfg["ytDlpPath"] = yt_dlp
                    save_bridge_config(cfg)
            if not folder:
                self._send_json(400, {"ok": False, "error": "Folder path is required"})
                return
            os.makedirs(folder, exist_ok=True)
            files = scan_folder(folder)
            self._send_json(200, {"ok": True, "folder": folder, "files": files})
            return

        if parsed.path == "/download":
            video_id = str(data.get("videoId") or "").strip()
            title = str(data.get("title") or "Track").strip()
            folder = str(data.get("folder") or "").strip()
            yt_dlp = str(data.get("ytDlpPath") or "yt-dlp").strip()
            ffmpeg = str(data.get("ffmpegPath") or "").strip()
            cookies_src = str(data.get("cookiesSource") or "").strip()

            if yt_dlp:
                cfg = load_bridge_config()
                if cfg.get("ytDlpPath") != yt_dlp:
                    cfg["ytDlpPath"] = yt_dlp
                    save_bridge_config(cfg)

            if not video_id or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
                self._send_json(400, {"ok": False, "error": "Invalid videoId"})
                return
            if not folder:
                self._send_json(400, {"ok": False, "error": "Folder path is required"})
                return

            os.makedirs(folder, exist_ok=True)
            existing = [f for f in scan_folder(folder) if f["videoId"] == video_id]
            if existing:
                self._send_json(200, {
                    "ok": True,
                    "skipped": True,
                    "videoId": video_id,
                    "filename": existing[0]["name"],
                })
                return

            safe_title = sanitize_filename(title)
            out_tmpl = os.path.join(folder, f"{safe_title} [{video_id}].%(ext)s")
            url = f"https://www.youtube.com/watch?v={video_id}"
            cmd = [
                yt_dlp,
                "-f", "bestaudio/best",
                "--remote-components", "ejs:github",
                "-x",
                "--audio-format", "mp3",
                "--audio-quality", "0",
                "--no-playlist",
                "-o", out_tmpl,
            ]
            if ffmpeg:
                cmd.extend(["--ffmpeg-location", ffmpeg])
            if cookies_src:
                if os.path.isfile(cookies_src) or cookies_src.lower().endswith(".txt"):
                    cmd.extend(["--cookies", cookies_src])
                else:
                    cmd.extend(["--cookies-from-browser", cookies_src])
            cmd.append(url)

            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=240,
                )
            except FileNotFoundError:
                err_msg = f"Executable not found: {yt_dlp}"
                print(f"[Bridge ERROR] {err_msg}", flush=True)
                self._send_json(500, {"ok": False, "error": err_msg})
                return
            except subprocess.TimeoutExpired:
                err_msg = "Download timed out"
                print(f"[Bridge ERROR] {err_msg}", flush=True)
                self._send_json(504, {"ok": False, "error": err_msg})
                return

            if proc.returncode != 0:
                lines = (proc.stderr or proc.stdout or "yt-dlp failed").strip().splitlines()
                err_tail = lines[-1] if lines else "yt-dlp failed"
                print(f"[Bridge ERROR] {video_id}: {err_tail}", flush=True)
                self._send_json(500, {"ok": False, "error": err_tail[:300]})
                return

            saved = [f for f in scan_folder(folder) if f["videoId"] == video_id]
            filename = saved[0]["name"] if saved else f"{safe_title} [{video_id}].mp3"
            self._send_json(200, {
                "ok": True,
                "skipped": False,
                "videoId": video_id,
                "filename": filename,
            })
            return

        self._send_json(404, {"ok": False, "error": "Unknown endpoint"})


if __name__ == "__main__":
    cfg = load_bridge_config()
    if not os.path.isfile(CONFIG_FILE):
        save_bridge_config(cfg)
    local_app_on = is_local_app_enabled()
    print(f"Single Hand DJ Offline Bridge listening on http://{HOST}:{PORT} (localApp={'ON' if local_app_on else 'OFF'})", flush=True)
    if local_app_on:
        if not os.path.isfile(LOCAL_INDEX_FILE):
            sync_local_app_files()
        else:
            threading.Thread(target=sync_local_app_files, daemon=True).start()
    start_daily_ytdlp_updater()
    server = ThreadingHTTPServer((HOST, PORT), BridgeHandler)
    if local_app_on and not CLI_NO_OPEN and cfg.get("localAppOpenBrowser", True):
        threading.Timer(0.8, lambda: webbrowser.open(f"http://{HOST}:{PORT}/")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBridge stopped.", flush=True)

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
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

BRIDGE_VERSION = "0.1.2"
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

REMOTE_LOCK = threading.Lock()
REMOTE_STATE = {"updatedAt": 0, "deckA": {}, "deckB": {}, "crossfade": 0, "autoDJ": False, "queue": [], "playlistName": ""}
REMOTE_CMDS = []
REMOTE_CMD_SEQ = 0


def get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def load_bridge_config() -> dict:
    defaults = {
        "serveLocalApp": False,
        "localAppOpenBrowser": True,
        "localAppUrl": DEFAULT_APP_URLS[0],
        "remoteControlEnabled": True,
        "remotePin": f"{random.randint(1000, 9999)}",
    }
    try:
        if os.path.isfile(CONFIG_FILE):
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    merged = dict(defaults)
                    merged.update(data)
                    if not merged.get("remotePin"):
                        merged["remotePin"] = defaults["remotePin"]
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


REMOTE_HTML = r"""<!DOCTYPE html>
<html lang="el">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
<title>Single Hand DJ - Remote</title>
<style>
  :root { --bg:#09090b; --card:#18181b; --bd:#27272a; --txt:#f4f4f5; --mut:#a1a1aa; --a:#3b82f6; --b:#f59e0b; --ok:#22c55e; --err:#ef4444; }
  * { box-sizing:border-box; margin:0; padding:0; -webkit-tap-highlight-color:transparent; }
  body { font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; background:var(--bg); color:var(--txt); padding:10px; max-width:540px; margin:0 auto; }
  .hdr { display:flex; justify-content:space-between; align-items:center; margin-bottom:10px; }
  .hdr h1 { font-size:1.05em; }
  .badge { font-size:0.75em; padding:3px 8px; border-radius:99px; background:#27272a; color:var(--mut); }
  .badge.on { background:#14532d; color:#86efac; }
  .card { background:var(--card); border:1px solid var(--bd); border-radius:12px; padding:10px; margin-bottom:10px; }
  .decks { display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:10px; }
  .deck { background:var(--card); border:1px solid var(--bd); border-radius:12px; padding:10px; display:flex; flex-direction:column; gap:6px; }
  .deck.a { border-color:#1d4ed8; }
  .deck.b { border-color:#b45309; }
  .d-lbl { font-size:0.75em; font-weight:700; color:var(--mut); display:flex; justify-content:space-between; }
  .d-title { font-size:0.84em; font-weight:600; min-height:2.4em; overflow:hidden; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; }
  .d-time { font-size:0.75em; color:var(--mut); }
  button { background:#27272a; color:var(--txt); border:1px solid #3f3f46; border-radius:8px; padding:10px; font-weight:600; font-size:0.9em; cursor:pointer; }
  button:active { opacity:0.8; transform:scale(0.98); }
  .btn-play { background:var(--ok); color:#052e16; border-color:var(--ok); }
  .btn-play.playing { background:#eab308; color:#422006; border-color:#eab308; }
  .xf-row { display:flex; gap:6px; margin-top:8px; }
  .xf-row button { flex:1; padding:8px; font-size:0.8em; }
  input[type=range] { width:100%; height:30px; accent-color:var(--a); }
  .row { display:flex; gap:6px; }
  input[type=text], input[type=password] { flex:1; min-width:0; background:#09090b; color:var(--txt); border:1px solid #3f3f46; border-radius:8px; padding:9px 10px; font-size:0.9em; }
  .q-list { display:flex; flex-direction:column; gap:6px; max-height:46dvh; overflow-y:auto; margin-top:8px; }
  .q-item { background:#09090b; border:1px solid var(--bd); border-radius:8px; padding:8px; display:flex; flex-direction:column; gap:6px; }
  .q-item.played { opacity:0.55; }
  .q-t { font-size:0.84em; font-weight:600; }
  .q-btns { display:flex; gap:6px; }
  .q-btns button { flex:1; padding:6px; font-size:0.76em; }
  .toast { position:fixed; bottom:14px; left:50%; transform:translateX(-50%); background:#18181b; border:1px solid #3f3f46; padding:8px 14px; border-radius:99px; font-size:0.82em; display:none; z-index:99; }
</style>
</head>
<body>
  <div class="hdr">
    <h1>📱 Single Hand DJ Remote</h1>
    <span class="badge" id="conn-badge">Σύνδεση...</span>
  </div>

  <div class="card" id="pin-card" style="display:none;">
    <div style="font-size:0.86em; margin-bottom:8px; color:var(--mut);">Βάλε τον 4-ψήφιο κωδικό από το PC:</div>
    <div class="row">
      <input type="password" id="pin-inp" inputmode="numeric" placeholder="PIN (π.χ. 1234)" />
      <button class="btn-play" onclick="savePin()">Σύνδεση</button>
    </div>
  </div>

  <div id="remote-main" style="display:none;">
    <div class="decks">
      <div class="deck a">
        <div class="d-lbl"><span>DECK A</span><span id="a-state">—</span></div>
        <div class="d-title" id="a-title">Άδειο</div>
        <div class="d-time" id="a-time">00:00 / 00:00</div>
        <button class="btn-play" id="a-btn" onclick="sendCmd('playPauseA')">▶ Play / Pause</button>
      </div>
      <div class="deck b">
        <div class="d-lbl"><span>DECK B</span><span id="b-state">—</span></div>
        <div class="d-title" id="b-title">Άδειο</div>
        <div class="d-time" id="b-time">00:00 / 00:00</div>
        <button class="btn-play" id="b-btn" onclick="sendCmd('playPauseB')">▶ Play / Pause</button>
      </div>
    </div>

    <div class="card">
      <div style="display:flex; justify-content:space-between; font-size:0.8em; color:var(--mut); margin-bottom:4px;">
        <span>CROSSFADER</span><span id="xf-val">A</span>
      </div>
      <input type="range" id="xf-slider" min="0" max="100" value="0" oninput="onXfInput(this.value)" />
      <div class="xf-row">
        <button onclick="setXf(0)">100% A</button>
        <button onclick="setXf(50)">50 / 50</button>
        <button onclick="setXf(100)">100% B</button>
      </div>
      <div class="xf-row" style="margin-top:8px;">
        <button id="autodj-btn" onclick="sendCmd('toggleAutoDJ')">🤖 Auto-DJ: OFF</button>
        <button style="background:#1d4ed8; border-color:#2563eb;" onclick="sendCmd('mixNow')">🔀 Mix Now</button>
      </div>
    </div>

    <div class="card">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
        <span style="font-size:0.82em; font-weight:700; color:var(--mut);" id="pl-name">ΛΙΣΤΑ PC</span>
        <span style="font-size:0.78em; color:var(--mut);" id="q-cnt">0</span>
      </div>
      <div class="row">
        <input type="text" id="add-inp" placeholder="YouTube URL ή τίτλος για προσθήκη..." onkeydown="if(event.key==='Enter') addTrackRemote()" />
        <button onclick="addTrackRemote()">➕</button>
      </div>
      <div class="q-list" id="q-list"></div>
    </div>
  </div>

  <div class="toast" id="toast"></div>
<script>
  const qs = new URLSearchParams(location.search);
  let pin = qs.get('pin') || localStorage.getItem('shdj_remote_pin') || '';
  if (pin) localStorage.setItem('shdj_remote_pin', pin);
  let xfDragging = false;
  let lastXfSent = 0;

  function toast(msg) {
    const t = document.getElementById('toast');
    t.textContent = msg; t.style.display = 'block';
    clearTimeout(window._tt); window._tt = setTimeout(() => t.style.display = 'none', 1800);
  }

  function fmt(sec) {
    sec = Math.max(0, Math.floor(Number(sec) || 0));
    const m = String(Math.floor(sec / 60)).padStart(2, '0');
    const s = String(sec % 60).padStart(2, '0');
    return `${m}:${s}`;
  }

  function savePin() {
    pin = (document.getElementById('pin-inp').value || '').trim();
    if (!pin) return;
    localStorage.setItem('shdj_remote_pin', pin);
    pollState();
  }

  async function sendCmd(cmd, payload = {}) {
    try {
      const res = await fetch('/remote/cmd', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ pin, cmd, payload })
      });
      if (res.status === 401) { showPinPrompt(); return; }
      const d = await res.json();
      if (d.ok) toast('✓ Εστάλη');
    } catch (_) { toast('❌ Χωρίς σύνδεση'); }
  }

  function onXfInput(val) {
    xfDragging = true;
    clearTimeout(window._xfT);
    window._xfT = setTimeout(() => { xfDragging = false; }, 600);
    const now = Date.now();
    if (now - lastXfSent > 90) {
      lastXfSent = now;
      sendCmd('crossfade', { value: Number(val) });
    }
  }

  function setXf(val) {
    document.getElementById('xf-slider').value = val;
    sendCmd('crossfade', { value: val });
  }

  function addTrackRemote() {
    const inp = document.getElementById('add-inp');
    const q = (inp.value || '').trim();
    if (!q) return;
    sendCmd('addQuery', { query: q });
    inp.value = '';
  }

  function showPinPrompt() {
    document.getElementById('pin-card').style.display = 'block';
    document.getElementById('remote-main').style.display = 'none';
    document.getElementById('conn-badge').textContent = '🔒 PIN';
    document.getElementById('conn-badge').className = 'badge';
  }

  function renderState(st) {
    document.getElementById('pin-card').style.display = 'none';
    document.getElementById('remote-main').style.display = 'block';
    const alive = st.updatedAt && (Date.now() / 1000 - st.updatedAt < 8);
    const badge = document.getElementById('conn-badge');
    badge.textContent = alive ? '● PC Online' : '○ PC Αναμονή';
    badge.className = alive ? 'badge on' : 'badge';

    ['A', 'B'].forEach(id => {
      const dk = id === 'A' ? (st.deckA || {}) : (st.deckB || {});
      const p = id.toLowerCase();
      document.getElementById(`${p}-title`).textContent = dk.title || 'Άδειο';
      document.getElementById(`${p}-time`).textContent = `${fmt(dk.time)} / ${fmt(dk.duration)}`;
      document.getElementById(`${p}-state`).textContent = dk.playing ? '▶ ΠΑΙΖΕΙ' : '⏸ PAUSE';
      const btn = document.getElementById(`${p}-btn`);
      btn.textContent = dk.playing ? '⏸ Pause' : '▶ Play';
      btn.className = dk.playing ? 'btn-play playing' : 'btn-play';
    });

    if (!xfDragging) {
      document.getElementById('xf-slider').value = st.crossfade || 0;
    }
    const xf = Number(st.crossfade || 0);
    document.getElementById('xf-val').textContent = xf <= 5 ? '100% A' : (xf >= 95 ? '100% B' : `${100 - xf}% A / ${xf}% B`);

    const adj = document.getElementById('autodj-btn');
    adj.textContent = st.autoDJ ? '🤖 Auto-DJ: ON' : '🤖 Auto-DJ: OFF';
    adj.style.background = st.autoDJ ? '#14532d' : '#27272a';

    document.getElementById('pl-name').textContent = st.playlistName || 'ΛΙΣΤΑ PC';
    const q = Array.isArray(st.queue) ? st.queue : [];
    document.getElementById('q-cnt').textContent = `${q.length} κομμάτια`;
    const listEl = document.getElementById('q-list');
    const esc = (s) => String(s || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
    listEl.innerHTML = q.map(it => `
      <div class="q-item ${it.played ? 'played' : ''}">
        <div class="q-t">${it.idx + 1}. ${esc(it.title)}</div>
        <div class="q-btns">
          <button onclick="sendCmd('loadDeckA',{idx:${it.idx}})">→ Deck A</button>
          <button onclick="sendCmd('loadDeckB',{idx:${it.idx}})">→ Deck B</button>
          <button onclick="sendCmd('playNext',{idx:${it.idx}})">⏭️ Next</button>
        </div>
      </div>
    `).join('');
  }

  async function pollState() {
    if (!pin) { showPinPrompt(); return; }
    try {
      const res = await fetch(`/remote/state?pin=${encodeURIComponent(pin)}`);
      if (res.status === 401) { showPinPrompt(); return; }
      const d = await res.json();
      if (d && d.ok) renderState(d.state || {});
    } catch (_) {
      document.getElementById('conn-badge').textContent = '❌ Offline';
      document.getElementById('conn-badge').className = 'badge';
    }
  }
  pollState();
  setInterval(pollState, 700);
</script>
</body>
</html>
"""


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
        msg = fmt % args
        if "/remote/state" in msg or "/remote/poll" in msg:
            return
        print(f"[Bridge] {self.address_string()} - {msg}", flush=True)

    def _is_localhost(self) -> bool:
        return self.client_address[0] in ("127.0.0.1", "::1", "localhost")

    def _check_remote_pin(self, provided: str) -> bool:
        cfg = load_bridge_config()
        expected = str(cfg.get("remotePin") or "").strip()
        return bool(expected and str(provided or "").strip() == expected)

    def _send_cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def _send_json(self, code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(code)
            self._send_cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, OSError):
            pass

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        if not raw or not raw.strip():
            return {}
        return json.loads(raw.decode("utf-8"))

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors()
        self.send_header("Access-Control-Max-Age", "86400")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/remote":
            cfg = load_bridge_config()
            if not cfg.get("remoteControlEnabled", True):
                self._send_json(403, {"ok": False, "error": "Remote control is disabled"})
                return
            body = REMOTE_HTML.encode("utf-8")
            self.send_response(200)
            self._send_cors()
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == "/remote/info":
            if not self._is_localhost():
                self._send_json(403, {"ok": False, "error": "Localhost only"})
                return
            cfg = load_bridge_config()
            lan_ip = get_lan_ip()
            pin = str(cfg.get("remotePin") or "")
            self._send_json(200, {
                "ok": True,
                "enabled": bool(cfg.get("remoteControlEnabled", True)),
                "lanIp": lan_ip,
                "port": PORT,
                "remotePin": pin,
                "remoteUrl": f"http://{lan_ip}:{PORT}/remote?pin={pin}",
            })
            return

        if parsed.path == "/remote/state":
            qs = parse_qs(parsed.query)
            pin = (qs.get("pin") or [""])[0]
            if not self._is_localhost() and not self._check_remote_pin(pin):
                self._send_json(401, {"ok": False, "error": "Invalid PIN"})
                return
            with REMOTE_LOCK:
                st = dict(REMOTE_STATE)
            self._send_json(200, {"ok": True, "state": st})
            return

        if parsed.path == "/remote/poll":
            if not self._is_localhost():
                self._send_json(403, {"ok": False, "error": "Localhost only"})
                return
            qs = parse_qs(parsed.query)
            try:
                since = int((qs.get("since") or ["0"])[0])
            except Exception:
                since = 0
            with REMOTE_LOCK:
                cmds = [c for c in REMOTE_CMDS if c["id"] > since]
                last_id = REMOTE_CMD_SEQ
            self._send_json(200, {"ok": True, "cmds": cmds, "lastId": last_id})
            return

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
                "version": BRIDGE_VERSION,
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
            tmp_dir = tempfile.mkdtemp(prefix=".shdj_dl_", dir=folder)
            out_tmpl = os.path.join(tmp_dir, f"{safe_title} [{video_id}].%(ext)s")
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

                ready_files = [
                    f for f in sorted(os.listdir(tmp_dir))
                    if os.path.isfile(os.path.join(tmp_dir, f))
                    and os.path.splitext(f)[1].lower() in AUDIO_EXTS
                    and os.path.getsize(os.path.join(tmp_dir, f)) > 0
                ]
                if not ready_files:
                    err_msg = "No completed audio file produced"
                    print(f"[Bridge ERROR] {video_id}: {err_msg}", flush=True)
                    self._send_json(500, {"ok": False, "error": err_msg})
                    return

                filename = ready_files[0]
                os.replace(os.path.join(tmp_dir, filename), os.path.join(folder, filename))
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)

            self._send_json(200, {
                "ok": True,
                "skipped": False,
                "videoId": video_id,
                "filename": filename,
            })
            return

        if parsed.path == "/remote/state":
            if not self._is_localhost():
                self._send_json(403, {"ok": False, "error": "Localhost only"})
                return
            try:
                data = self._read_json()
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            with REMOTE_LOCK:
                REMOTE_STATE.clear()
                REMOTE_STATE.update(data if isinstance(data, dict) else {})
                REMOTE_STATE["updatedAt"] = time.time()
            self._send_json(200, {"ok": True})
            return

        if parsed.path == "/remote/cmd":
            try:
                data = self._read_json()
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})
                return
            if not self._check_remote_pin(data.get("pin", "")):
                self._send_json(401, {"ok": False, "error": "Invalid PIN"})
                return
            cmd = str(data.get("cmd") or "").strip()
            payload = data.get("payload") if isinstance(data.get("payload"), dict) else {}
            if not cmd:
                self._send_json(400, {"ok": False, "error": "Missing cmd"})
                return
            global REMOTE_CMD_SEQ
            with REMOTE_LOCK:
                REMOTE_CMD_SEQ += 1
                REMOTE_CMDS.append({"id": REMOTE_CMD_SEQ, "cmd": cmd, "payload": payload, "ts": time.time()})
                if len(REMOTE_CMDS) > 60:
                    del REMOTE_CMDS[:len(REMOTE_CMDS) - 60]
            self._send_json(200, {"ok": True, "id": REMOTE_CMD_SEQ})
            return

        self._send_json(404, {"ok": False, "error": "Unknown endpoint"})


if __name__ == "__main__":
    cfg = load_bridge_config()
    if not os.path.isfile(CONFIG_FILE):
        save_bridge_config(cfg)
    else:
        save_bridge_config(cfg)
    local_app_on = is_local_app_enabled()
    remote_on = bool(cfg.get("remoteControlEnabled", True))
    bind_host = "0.0.0.0" if remote_on else HOST
    print(f"Single Hand DJ Offline Bridge v{BRIDGE_VERSION} listening on http://{HOST}:{PORT} (localApp={'ON' if local_app_on else 'OFF'}, remote={'ON' if remote_on else 'OFF'})", flush=True)
    if remote_on:
        lan_ip = get_lan_ip()
        print(f"Mobile Remote URL: http://{lan_ip}:{PORT}/remote?pin={cfg.get('remotePin', '')}", flush=True)
    if local_app_on:
        if not os.path.isfile(LOCAL_INDEX_FILE):
            sync_local_app_files()
        else:
            threading.Thread(target=sync_local_app_files, daemon=True).start()
    start_daily_ytdlp_updater()
    server = ThreadingHTTPServer((bind_host, PORT), BridgeHandler)
    if local_app_on and not CLI_NO_OPEN and cfg.get("localAppOpenBrowser", True):
        threading.Timer(0.8, lambda: webbrowser.open(f"http://{HOST}:{PORT}/")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBridge stopped.", flush=True)

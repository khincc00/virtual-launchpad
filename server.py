#!/usr/bin/env python3
"""Server lokal Virtual Launchpad.

- Melayani file launchpad, bisa dibuka dari Android lewat Wi-Fi yang sama.
- Menerima POST /midi dari halaman lalu meneruskannya ke port MIDI virtual
  "Virtual Launchpad". Port ini yang dibaca Advanced Scene Switcher di OBS.

Dipakai dua cara:
- Langsung: ./.venv/bin/python server.py
- Lewat app Mac: mac/app.py (memanggil open_midi dan make_server di bawah)

Butuh: ./.venv/bin/python -m pip install python-rtmidi
Tanpa python-rtmidi, halaman tetap jalan, hanya pesan MIDI yang tidak terkirim.
"""
import functools
import http.server
import json
import os
import socket
import sys
import threading
import urllib.parse

PORT = int(os.environ.get("PORT", "8080"))
MIDI_PORT_NAME = "Virtual Launchpad"

# Saat dibundel PyInstaller, file web ada di folder sys._MEIPASS
ROOT = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))

# Folder suara yang bisa diisi user (mp3/wav/ogg), diatur oleh launcher. None = tidak dipakai.
EXTRA_SOUNDS = None
ALLOWED_SOUND_EXT = {".mp3", ".wav", ".ogg"}
UPLOAD_MAX_BYTES = 25 * 1024 * 1024

# Folder data user (pads.json), diatur oleh launcher. None = pad tidak disimpan di PC.
DATA_DIR = None
PADS_MAX_BYTES = 1024 * 1024

# Objek license.License, diatur oleh launcher (aplikasi Windows/Mac). None = tanpa license (mode server.py).
LICENSE = None


def licensed():
    return LICENSE is None or LICENSE.active


class SoundHub:
    """Menyiarkan perintah putar/berhenti suara ke halaman yang dibuka di PC (lewat /events)."""

    def __init__(self):
        self.cond = threading.Condition()
        self.seq = 0
        self.events = []  # (nomor, data)

    def publish(self, data):
        with self.cond:
            self.seq += 1
            self.events.append((self.seq, data))
            del self.events[:-50]
            self.cond.notify_all()

    def wait_after(self, last, timeout):
        with self.cond:
            self.cond.wait_for(lambda: self.seq > last, timeout)
            return [(s, d) for s, d in self.events if s > last]


HUB = SoundHub()


def open_midi():
    """Membuka port MIDI virtual. Mengembalikan None jika python-rtmidi belum terpasang."""
    try:
        import rtmidi

        midi_out = rtmidi.MidiOut()
        if sys.platform == "win32":
            # Windows tidak mendukung port virtual di rtmidi. Pakai port dari loopMIDI
            # yang namanya "Virtual Launchpad" (dibuat manual di loopMIDI).
            names = midi_out.get_ports()
            idx = next((i for i, n in enumerate(names) if MIDI_PORT_NAME.lower() in n.lower()), None)
            if idx is None:
                print(f"MIDI nonaktif: port '{MIDI_PORT_NAME}' tidak ditemukan. Buat port itu di loopMIDI.")
                return None
            midi_out.open_port(idx)
            print(f"MIDI: terhubung ke '{names[idx]}'")
            return midi_out
        midi_out.open_virtual_port(MIDI_PORT_NAME)
        print(f"MIDI: port virtual '{MIDI_PORT_NAME}' aktif")
        return midi_out
    except Exception as err:
        print(f"MIDI nonaktif ({err}). Jalankan: python -m pip install python-rtmidi")
        return None


class Handler(http.server.SimpleHTTPRequestHandler):
    midi_out = None  # diisi oleh make_server
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".mp3": "audio/mpeg",
        ".ogg": "audio/ogg",
        ".wav": "audio/wav",
    }

    def translate_path(self, path):
        clean = urllib.parse.unquote(urllib.parse.urlsplit(path).path)
        if clean.startswith("/sounds/"):
            # /sounds/<nama> dicari di EXTRA_SOUNDS (folder yang diisi user), lalu di folder bawaan.
            # Hanya file di dalam dua folder itu yang boleh dikirim.
            name = clean[len("/sounds/"):]
            for base in (EXTRA_SOUNDS, os.path.join(ROOT, "sounds")):
                if not base:
                    continue
                base = os.path.realpath(base)
                candidate = os.path.realpath(os.path.join(base, name))
                if os.path.isfile(candidate) and os.path.commonpath([base, candidate]) == base:
                    return candidate
            return os.path.join(ROOT, "sounds", "__tidak_ada__")  # menghasilkan 404
        return super().translate_path(path)

    def end_headers(self):
        # Halaman di APK berjalan dari origin lain, jadi perlu CORS
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def handle_upload(self):
        # Menerima file suara mentah (body = isi file, ?name= = nama file) dan menyimpannya di EXTRA_SOUNDS.
        if EXTRA_SOUNDS is None:
            return self.send_error(503, "Folder suara belum diatur")

        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        raw_name = (query.get("name") or [""])[0]
        name = os.path.basename(raw_name.replace("\\", "/")).strip()
        stem, ext = os.path.splitext(name)
        if not stem or ext.lower() not in ALLOWED_SOUND_EXT:
            return self.send_error(400, "Format harus mp3, wav, atau ogg")

        length = int(self.headers.get("Content-Length", 0))
        if length <= 0:
            return self.send_error(400, "File kosong")
        if length > UPLOAD_MAX_BYTES:
            return self.send_error(413, "File terlalu besar (maks 25 MB)")

        folder = os.path.realpath(EXTRA_SOUNDS)
        os.makedirs(folder, exist_ok=True)
        target = os.path.join(folder, name)
        n = 2
        while os.path.exists(target):  # jangan menimpa file yang sudah ada
            target = os.path.join(folder, f"{stem}-{n}{ext}")
            n += 1

        data = self.rfile.read(length)
        try:
            with open(target, "wb") as f:
                f.write(data)
        except OSError as err:
            return self.send_error(500, f"Gagal menyimpan: {err}")

        body = json.dumps({"src": "sounds/" + os.path.basename(target)}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def is_local(self):
        # Aktivasi hanya boleh dari PC/Mac itu sendiri, bukan dari HP di Wi-Fi
        return self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def same_origin(self):
        # Server mengirim CORS "*", jadi situs lain di browser bisa memanggil localhost.
        # Endpoint license (termasuk baca clipboard) hanya untuk halaman launchpad sendiri.
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        parts = urllib.parse.urlsplit(origin)
        port = self.server.server_address[1]
        return parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1") and parts.port == port

    def send_json(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_locked(self):
        self.send_json(403, {"locked": True, "reason": "Aplikasi belum diaktifkan. Masukkan license key di PC/Mac."})

    def license_info(self):
        if LICENSE is None:
            return {"required": False, "active": True, "local": self.is_local()}
        return {"required": True, "local": self.is_local(), **LICENSE.info()}

    def read_json_body(self, limit=16 * 1024):
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0 or length > limit:
            return None
        try:
            return json.loads(self.rfile.read(length))
        except ValueError:
            return None

    def handle_license_post(self, route):
        if LICENSE is None:
            return self.send_json(404, {"reason": "License tidak dipakai"})
        if not self.is_local() or not self.same_origin():
            return self.send_json(403, {"reason": "Aktivasi hanya bisa dari PC/Mac yang menjalankan aplikasi."})
        if route == "/license/paste":
            from license import read_clipboard

            return self.send_json(200, {"text": read_clipboard().strip()[:200]})
        data = self.read_json_body()
        if not isinstance(data, dict):
            return self.send_json(400, {"reason": "Data tidak valid"})
        LICENSE.activate(str(data.get("key", ""))[:100])
        return self.send_json(200, self.license_info())

    def do_GET(self):
        if self.path.split("?")[0] == "/license":
            return self.send_json(200, self.license_info())
        if self.path.split("?")[0] == "/pads":
            return self.handle_get_pads()
        if self.path.split("?")[0] == "/events":
            return self.handle_events()
        return super().do_GET()

    def handle_events(self):
        # Aliran Server-Sent Events: halaman di PC menerima perintah suara dari HP
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        last = HUB.seq
        try:
            while True:
                items = HUB.wait_after(last, 15)
                if not items:
                    self.wfile.write(b": ping\n\n")  # menjaga koneksi tetap hidup
                for seq, data in items:
                    last = seq
                    payload = json.dumps(data, ensure_ascii=False)
                    self.wfile.write(f"id: {seq}\ndata: {payload}\n\n".encode("utf-8"))
                self.wfile.flush()
        except OSError:
            return  # halaman sudah ditutup

    def handle_play(self):
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0 or length > 64 * 1024:
            return self.send_error(400, "Data tidak valid")
        try:
            data = json.loads(self.rfile.read(length))
        except ValueError:
            return self.send_error(400, "JSON tidak valid")
        if not isinstance(data, dict):
            return self.send_error(400, "Harus berupa objek")

        if data.get("action") == "stop":
            HUB.publish({"action": "stop"})
        else:
            src = str(data.get("src", ""))
            if not src.startswith("sounds/") or ".." in src or "\\" in src:
                return self.send_error(400, "Path suara tidak valid")
            try:
                volume = min(1.0, max(0.0, float(data.get("volume", 1))))
            except (TypeError, ValueError):
                volume = 1.0
            HUB.publish({"action": "play", "src": src, "volume": volume})
        self.send_response(204)
        self.end_headers()

    def handle_get_pads(self):
        # Pad yang tersimpan di PC. 404 kalau belum pernah disimpan.
        path = os.path.join(DATA_DIR, "pads.json") if DATA_DIR else None
        if not path or not os.path.isfile(path):
            return self.send_error(404, "Belum ada pad tersimpan")
        with open(path, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def handle_save_pads(self):
        if DATA_DIR is None:
            return self.send_error(503, "Folder data belum diatur")
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0 or length > PADS_MAX_BYTES:
            return self.send_error(400, "Data pad tidak valid")
        try:
            pads = json.loads(self.rfile.read(length))
        except ValueError:
            return self.send_error(400, "JSON tidak valid")
        if not isinstance(pads, list):
            return self.send_error(400, "Harus berupa daftar pad")

        os.makedirs(DATA_DIR, exist_ok=True)
        path = os.path.join(DATA_DIR, "pads.json")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(pads, f, ensure_ascii=False)
        os.replace(tmp, path)  # ganti file sekaligus, supaya tidak rusak kalau mati di tengah
        self.send_response(204)
        self.end_headers()

    def do_POST(self):
        route = self.path.split("?")[0]
        if route in ("/license", "/license/paste"):
            return self.handle_license_post(route)
        if not licensed():
            return self.send_locked()  # fitur utama terkunci sampai license aktif
        if self.path.startswith("/upload-sound"):
            return self.handle_upload()
        if self.path.split("?")[0] == "/pads":
            return self.handle_save_pads()
        if self.path.split("?")[0] == "/play":
            return self.handle_play()
        if self.path != "/midi":
            return self.send_error(404)

        length = int(self.headers.get("Content-Length", 0))
        try:
            msg = json.loads(self.rfile.read(length) or b"{}")
            note = int(msg["note"])
            velocity = int(msg.get("velocity", 127))
            channel = int(msg.get("channel", 1)) - 1
            duration = float(msg.get("duration", 100)) / 1000
        except (KeyError, ValueError, TypeError):
            return self.send_error(400, "Format pesan MIDI salah")

        if self.midi_out is None:
            return self.send_error(503, "Port MIDI belum aktif di server")

        note_on = 0x90 | channel
        note_off = 0x80 | channel
        self.midi_out.send_message([note_on, note, velocity])
        threading.Timer(duration, self.midi_out.send_message, args=([note_off, note, 0],)).start()

        self.send_response(204)
        self.end_headers()

    def log_message(self, fmt, *args):
        if self.path == "/midi":
            return
        super().log_message(fmt, *args)


def make_server(port, midi_out, root=ROOT):
    handler = type("LaunchpadHandler", (Handler,), {"midi_out": midi_out})
    handler = functools.partial(handler, directory=root)
    return http.server.ThreadingHTTPServer(("0.0.0.0", port), handler)


def lan_ip():
    # Alamat yang dipakai untuk keluar ke jaringan, biasanya IP Wi-Fi Mac
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


if __name__ == "__main__":
    if EXTRA_SOUNDS is None:
        EXTRA_SOUNDS = os.path.join(ROOT, "sounds")  # mode server.py: upload masuk ke folder sounds
    if DATA_DIR is None:
        DATA_DIR = ROOT  # mode server.py: pads.json disimpan di folder project
    midi_out = open_midi()
    server = make_server(PORT, midi_out)
    print(f"Launchpad di Mac:     http://localhost:{PORT}")
    print(f"Launchpad di Android: http://{lan_ip()}:{PORT}  (HP harus di Wi-Fi yang sama)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if midi_out is not None:
            midi_out.close_port()

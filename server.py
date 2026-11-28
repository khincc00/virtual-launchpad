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

    def do_POST(self):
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

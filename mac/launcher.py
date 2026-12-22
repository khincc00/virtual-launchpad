"""Virtual Launchpad untuk Mac -> "Virtual Launchpad.app"

Sama seperti windows/launcher.py: menjalankan server launchpad (server.py) dan port MIDI
"Virtual Launchpad", lalu menampilkan launchpad di jendela aplikasi sendiri (pywebview, WebKit).
Kalau jendela tidak bisa dibuka, halaman dibuka di browser default.

Paksa pakai browser: set VL_NO_WINDOW=1.
"""
import os
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser

if not getattr(sys, "frozen", False):
    # Saat dijalankan langsung (bukan .app), ambil server.py dari folder project.
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import server  # noqa: E402  (server.py ikut dibundel)
import license  # noqa: E402  (license.py ikut dibundel)

APP_TITLE = "Virtual Launchpad"
# Folder yang sama dengan yang dipakai app Native sebelumnya, jadi suara dan config lama tetap ada.
SUPPORT_DIR = os.path.expanduser("~/Library/Application Support/VirtualLaunchpad")
LOG_DIR = os.path.expanduser("~/Library/Logs/VirtualLaunchpad")


def setup_log():
    # App .app tidak punya terminal, jadi stdout/stderr dialihkan ke file log.
    if getattr(sys, "frozen", False):
        os.makedirs(LOG_DIR, exist_ok=True)
        log_file = open(os.path.join(LOG_DIR, "launcher.log"), "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log_file


def applescript_string(text):
    # Ubah teks jadi literal AppleScript; baris baru jadi "return"
    lines = text.split("\n")
    quoted = ['"' + line.replace("\\", "\\\\").replace('"', '\\"') + '"' for line in lines]
    return " & return & ".join(quoted)


def show_error(text):
    print(text)
    script = (
        f"display dialog {applescript_string(text)} "
        'buttons {"OK"} default button "OK" with title "Virtual Launchpad" with icon stop'
    )
    subprocess.run(["osascript", "-e", script], capture_output=True)


def wait_for_server(port, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=0.5).close()
            return True
        except Exception:
            time.sleep(0.1)
    return False


def wait_forever():
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass


def open_in_browser(url):
    webbrowser.open(url)
    print(f"Launchpad dibuka di browser: {url}")
    print("Tekan Ctrl+C untuk menghentikan.")
    wait_forever()


def open_window(url):
    if os.environ.get("VL_NO_WINDOW") == "1":
        return open_in_browser(url)
    try:
        import webview  # pywebview
    except ImportError:
        return open_in_browser(url)
    try:
        webview.create_window(APP_TITLE, url, width=1280, height=760, min_size=(800, 520))
        webview.start()  # blok sampai jendela ditutup
    except Exception:
        traceback.print_exc()
        print("Jendela aplikasi gagal dibuka, membuka browser sebagai gantinya.")
        open_in_browser(url)


def main():
    setup_log()

    # Suara tambahan: mp3/wav/ogg di folder ini, dipakai lewat path "sounds/nama-file.mp3" di pad.
    sounds_dir = os.environ.get("VL_SOUNDS_DIR") or os.path.join(SUPPORT_DIR, "sounds")
    os.makedirs(sounds_dir, exist_ok=True)
    server.EXTRA_SOUNDS = sounds_dir
    print(f"Folder suara: {sounds_dir}")

    # Pad yang disimpan dari halaman disimpan di folder ini sebagai pads.json.
    server.DATA_DIR = os.environ.get("VL_DATA_DIR") or SUPPORT_DIR
    os.makedirs(server.DATA_DIR, exist_ok=True)
    print(f"Folder data: {server.DATA_DIR}")

    # License (license.khincreator.com): pad, MIDI, dan suara terkunci sampai key diaktifkan di halaman.
    server.LICENSE = license.License()
    print(f"License: {server.LICENSE.status} ({server.LICENSE.path})")

    midi_out = server.open_midi()
    try:
        httpd = server.make_server(server.PORT, midi_out)
    except OSError as err:
        show_error(
            f"Port {server.PORT} sudah dipakai program lain (misalnya server.py atau aplikasi lain).\n"
            f"Tutup program itu lalu buka lagi.\n\n{err}"
        )
        if midi_out is not None:
            midi_out.close_port()
        return

    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://localhost:{server.PORT}"
    print(f"Launchpad di Mac ini: {url}")
    print(f"Launchpad di HP     : http://{server.lan_ip()}:{server.PORT}  (HP harus di Wi-Fi yang sama)")
    wait_for_server(server.PORT)

    try:
        open_window(url)
    finally:
        httpd.shutdown()
        httpd.server_close()
        if midi_out is not None:
            midi_out.close_port()


if __name__ == "__main__":
    main()

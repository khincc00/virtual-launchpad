"""Virtual Launchpad sebagai script OBS.

Pasang: OBS → Tools → Scripts → tombol + → pilih file ini.

Saat script dimuat, server launchpad (server.py) otomatis dijalankan, termasuk
port MIDI "Virtual Launchpad" untuk Advanced Scene Switcher. Dari panel script
kamu bisa:
- menambahkan Browser Source launchpad ke scene aktif (dengan satu klik),
- membuka launchpad di browser,
- mengganti port atau memulai ulang server.

Script ini hanya memakai library standar Python. Server dijalankan dengan
Python di .venv folder ini (lihat README), jadi tidak perlu memasang apa pun
ke Python milik OBS. Python OBS tetap harus diatur di Tools → Scripts → Python Settings.
"""
import os
import socket
import subprocess
import sys
import webbrowser

import obspython as obs

DEFAULT_PORT = 8080
BROWSER_SOURCE_NAME = "Virtual Launchpad"

server_proc = None   # proses server.py yang dijalankan script ini
server_log = None    # file log untuk proses tersebut
current_port = DEFAULT_PORT


def log(level, message):
    obs.script_log(level, f"[Virtual Launchpad] {message}")


def script_dir():
    try:
        return script_path()  # disediakan OBS: folder tempat script berada
    except NameError:
        return os.path.dirname(os.path.abspath(__file__))


def port_open(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def find_python(folder):
    if sys.platform == "win32":
        candidates = [os.path.join(folder, ".venv", "Scripts", "python.exe")]
    else:
        candidates = [
            os.path.join(folder, ".venv", "bin", "python"),
            "/opt/homebrew/bin/python3",
            "/usr/local/bin/python3",
            "/usr/bin/python3",
        ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def stop_server():
    global server_proc, server_log
    if server_proc is not None and server_proc.poll() is None:
        server_proc.terminate()
        try:
            server_proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            server_proc.kill()
        log(obs.LOG_INFO, "Server launchpad dihentikan.")
    server_proc = None
    if server_log is not None:
        server_log.close()
        server_log = None


def start_server(port):
    global server_proc, server_log, current_port
    current_port = port

    if server_proc is not None and server_proc.poll() is None:
        return  # sudah berjalan

    if port_open(port):
        # Mungkin server.py sudah dijalankan manual dari Terminal. Pakai yang itu.
        log(obs.LOG_INFO, f"Port {port} sudah dipakai, memakai server yang sudah berjalan.")
        return

    folder = script_dir()
    python = find_python(folder)
    if python is None:
        log(obs.LOG_ERROR, "Python tidak ditemukan. Buat .venv di folder ini (lihat README).")
        return

    server_log = open(os.path.join(folder, "server.log"), "a", encoding="utf-8")
    env = dict(os.environ, PORT=str(port), PYTHONUNBUFFERED="1")
    extra = {}
    if sys.platform == "win32":
        extra["creationflags"] = subprocess.CREATE_NO_WINDOW  # tanpa jendela konsol
    server_proc = subprocess.Popen(
        [python, os.path.join(folder, "server.py")],
        cwd=folder,
        env=env,
        stdout=server_log,
        stderr=subprocess.STDOUT,
        **extra,
    )
    log(obs.LOG_INFO, f"Server launchpad dijalankan di http://localhost:{port}")


def restart_server(port):
    stop_server()
    start_server(port)


def launchpad_url(port, overlay=False):
    url = f"http://localhost:{port}"
    return url + "/?overlay=1" if overlay else url


# ---------- Callback tombol di panel script ----------

def on_open_browser(props, prop):
    webbrowser.open(launchpad_url(current_port))
    return False


def on_restart_server(props, prop):
    restart_server(current_port)
    return False


def on_add_browser_source(props, prop):
    scene_src = obs.obs_frontend_get_current_scene()
    if scene_src is None:
        log(obs.LOG_WARNING, "Tidak ada scene aktif.")
        return False

    scene = obs.obs_scene_from_source(scene_src)
    settings = obs.obs_data_create()
    obs.obs_data_set_string(settings, "url", launchpad_url(current_port, overlay=True))
    obs.obs_data_set_int(settings, "width", 1280)
    obs.obs_data_set_int(settings, "height", 720)

    # Kalau source sudah ada, cukup perbarui URL-nya supaya tidak dobel.
    source = obs.obs_get_source_by_name(BROWSER_SOURCE_NAME)
    if source is None:
        source = obs.obs_source_create("browser_source", BROWSER_SOURCE_NAME, settings, None)
    else:
        obs.obs_source_update(source, settings)

    if obs.obs_scene_find_source(scene, BROWSER_SOURCE_NAME) is None:
        obs.obs_scene_add(scene, source)
        log(obs.LOG_INFO, f"Browser Source '{BROWSER_SOURCE_NAME}' ditambahkan ke scene aktif.")
    else:
        log(obs.LOG_INFO, f"'{BROWSER_SOURCE_NAME}' sudah ada di scene aktif, URL diperbarui.")

    obs.obs_source_release(source)
    obs.obs_data_release(settings)
    obs.obs_source_release(scene_src)
    return False


# ---------- Hook siklus hidup script ----------

def script_description():
    return (
        "<h2>Virtual Launchpad</h2>"
        "<p>Menjalankan launchpad dan port MIDI \"Virtual Launchpad\" dari dalam OBS. "
        "Tambahkan launchpad sebagai Browser Source ke scene dengan satu klik.</p>"
    )


def script_properties():
    props = obs.obs_properties_create()
    obs.obs_properties_add_int(props, "port", "Port server", 1, 65535, 1)
    obs.obs_properties_add_text(
        props,
        "info",
        f"Kontrol: http://localhost:{current_port}\nOverlay: http://localhost:{current_port}/?overlay=1",
        obs.OBS_TEXT_INFO,
    )
    obs.obs_properties_add_button(props, "btn_add_source", "Tambah ke scene aktif (Browser Source)", on_add_browser_source)
    obs.obs_properties_add_button(props, "btn_open", "Buka launchpad di browser", on_open_browser)
    obs.obs_properties_add_button(props, "btn_restart", "Mulai ulang server", on_restart_server)
    return props


def script_defaults(settings):
    obs.obs_data_set_default_int(settings, "port", DEFAULT_PORT)


def script_load(settings):
    port = obs.obs_data_get_int(settings, "port") or DEFAULT_PORT
    start_server(port)


def script_update(settings):
    global current_port
    port = obs.obs_data_get_int(settings, "port") or DEFAULT_PORT
    if port != current_port:
        restart_server(port)


def script_unload():
    stop_server()

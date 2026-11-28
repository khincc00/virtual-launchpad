"""Soundboard: memutar suara langsung di Mac saat pad dipicu.

Membaca Note On dari port MIDI yang namanya mengandung kata tertentu (default "Bluetooth",
yaitu HP lewat Bluetooth MIDI). Note 36 = file pertama di folder sounds/, note 37 = kedua, dan seterusnya.

Dipakai dari app Mac (mac/app.py). Bisa juga dijalankan sendiri untuk tes:
    ./.venv/bin/python soundboard.py "Virtual Launchpad"
"""
import glob
import os
import subprocess
import sys
import threading
import time

import rtmidi

FIRST_NOTE = 36


def sound_files(root):
    return sorted(glob.glob(os.path.join(root, "sounds", "*.wav")))


def play(path):
    # afplay bawaan macOS. Tidak menunggu selesai, jadi beberapa suara bisa berbunyi bersamaan
    subprocess.Popen(["afplay", path])


def run(port_match, root, stop_event):
    files = sound_files(root)
    print(f"Soundboard: {len(files)} suara, note {FIRST_NOTE}–{FIRST_NOTE + len(files) - 1}")

    while not stop_event.is_set():
        mi = rtmidi.MidiIn()
        names = mi.get_ports()
        idx = next((i for i, n in enumerate(names) if port_match.lower() in n.lower()), None)
        if idx is None:
            mi.close_port()
            time.sleep(2)  # menunggu HP tersambung
            continue

        mi.open_port(idx)
        print(f"Soundboard: membaca '{names[idx]}'")
        while not stop_event.is_set():
            msg = mi.get_message()
            if msg is None:
                time.sleep(0.005)
                continue
            data, _ = msg
            is_note_on = len(data) == 3 and (data[0] & 0xF0) == 0x90 and data[2] > 0
            if is_note_on:
                slot = data[1] - FIRST_NOTE
                if 0 <= slot < len(files):
                    print(f"Soundboard: note {data[1]} → {os.path.basename(files[slot])}")
                    play(files[slot])
        mi.close_port()


def start(port_match, root):
    stop_event = threading.Event()
    thread = threading.Thread(target=run, args=(port_match, root, stop_event), daemon=True)
    thread.start()
    return stop_event


if __name__ == "__main__":
    match = sys.argv[1] if len(sys.argv) > 1 else "Bluetooth"
    stop = start(match, os.path.dirname(os.path.abspath(__file__)))
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop.set()

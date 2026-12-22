"""Soundboard Virtual Launchpad untuk Mac.

HP mengirim MIDI lewat Bluetooth. App ini membaca Note On dari HP dan memutar suara di Mac.
Tidak butuh server: semuanya lewat Bluetooth MIDI.
"""
import os
import subprocess
import sys

import soundboard

# Saat dibundel PyInstaller, file ada di sys._MEIPASS. Saat dijalankan dari source, ada di folder project.
ROOT = (
    sys._MEIPASS
    if getattr(sys, "frozen", False)
    else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
BLUETOOTH_PORT = "Bluetooth"


def applescript_string(text):
    # Ubah teks jadi literal AppleScript; baris baru jadi "return"
    lines = text.split("\n")
    quoted = ['"' + line.replace("\\", "\\\\").replace('"', '\\"') + '"' for line in lines]
    return " & return & ".join(quoted)


def dialog(text, button):
    """Menampilkan dialog sampai tombol ditekan atau dialog ditutup."""
    script = (
        f"display dialog {applescript_string(text)} "
        f'buttons {{"{button}"}} default button "{button}" '
        'with title "Virtual Launchpad"'
    )
    return subprocess.run(["osascript", "-e", script], capture_output=True, text=True).returncode == 0


def main():
    stop = soundboard.start(BLUETOOTH_PORT, ROOT)
    text = (
        "Soundboard berjalan.\n\n"
        "Menunggu HP lewat Bluetooth MIDI.\n"
        "Note 36–43 memutar suara di folder sounds (slot 1–8)."
    )
    try:
        dialog(text, "Stop")  # dialog menahan app tetap hidup sampai Stop
    finally:
        stop.set()


if __name__ == "__main__":
    main()

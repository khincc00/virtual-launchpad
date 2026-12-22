"""License Virtual Launchpad (server license.khincreator.com), dipakai versi Windows dan Mac.

Port Python dari kit "CONNECTOR SERVER LICENSI" (khin_license.py + aturan KhinLicense.swift / khin-license Rust):
- Key dimasukkan sekali per perangkat. Setelah aktif, aplikasi tidak menghubungi server lagi.
- Device ID = SHA-256 (hex kecil) dari hardware ID: macOS IOPlatformUUID, Windows MachineGuid.
  Gagal baca -> "fallback:" + 32 hex acak yang disimpan di folder vendor.
- File aktivasi: <AppData>/Virtual Launchpad/virtuallaunchpad.license
  (macOS ~/Library/Application Support, Windows %APPDATA%). Format dan checksum sama dengan KhinLicense.swift.
  Salinan dari perangkat lain atau file yang diedit diabaikan.
- Offline, timeout, HTTP 5xx, 429, atau balasan bukan JSON tidak pernah mencabut license.
  Hanya valid:false yang menonaktifkan, dan reason dari server ditampilkan apa adanya (maks 300 karakter).
"""
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

ENDPOINT = "https://license.khincreator.com/verify"
PRODUCT = "virtuallaunchpad"  # harus sama persis dengan slug di panel admin
VENDOR_FOLDER = "Virtual Launchpad"
# JANGAN diubah setelah rilis: kalau berubah, semua pembeli harus aktivasi ulang.
CHECKSUM_SALT = "VirtualLaunchpad.Activation.v1.f1f86ebcbce4"

UNLICENSED, ACTIVE, REVOKED = "unlicensed", "active", "revoked"


def _app_data_dir():
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support")
    if sys.platform == "win32":
        return os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")


def _sha256_hex(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _hidden_window_flags():
    # Jangan munculkan jendela konsol saat memanggil program dari .exe --windowed
    return 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW


def hardware_id():
    try:
        if sys.platform == "darwin":
            out = subprocess.check_output(["/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice"], text=True)
            m = re.search(r'"IOPlatformUUID"\s*=\s*"([^"]+)"', out)
            return m.group(1).strip() if m else ""
        if sys.platform == "win32":
            import winreg

            flags = winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0)  # baca registry 64-bit
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0, flags) as k:
                return str(winreg.QueryValueEx(k, "MachineGuid")[0]).strip()
        with open("/etc/machine-id") as f:
            return f.read().strip()
    except Exception:
        return ""


def evaluate(code, body, product=PRODUCT):
    """Nilai balasan server. Mengembalikan ("valid"|"invalid"|"network", pesan)."""
    unknown = (
        f"Server license sedang bermasalah (HTTP {code}). Coba lagi beberapa saat lagi."
        if code >= 500
        else f"Balasan server license tidak dikenali (HTTP {code}). Coba lagi nanti."
    )
    try:
        j = json.loads(body)
        valid = j["valid"]
        if not isinstance(valid, bool):
            raise ValueError
    except Exception:
        return "network", unknown
    if code >= 500:
        return "network", unknown
    if code == 429:
        return "network", "Terlalu banyak percobaan. Tunggu beberapa menit lalu coba lagi."
    if valid and 200 <= code < 300:
        if j.get("product") and j["product"] != product:
            return "invalid", "License key ini bukan untuk aplikasi ini."
        return "valid", ""
    if not valid:
        reason = str(j.get("reason") or "").strip()
        return "invalid", (reason[:300] if reason else "License key tidak valid.")
    return "network", unknown


def verify(key, device, product=PRODUCT, timeout=10):
    """Satu permintaan /verify. Mengembalikan (status, pesan, body mentah)."""
    if not ENDPOINT.startswith("https://"):
        return "network", "Endpoint license harus HTTPS.", ""
    body = json.dumps({"key": key, "product": product, "device": device}).encode("utf-8")
    req = urllib.request.Request(ENDPOINT, data=body, method="POST", headers={
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": f"KhinLicense-Py/1.0 ({product})",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            code, raw = r.status, r.read(64 * 1024)
    except urllib.error.HTTPError as e:
        code, raw = e.code, e.read(64 * 1024)
    except Exception:
        return "network", "Tidak bisa terhubung ke server license. Periksa koneksi internet lalu coba lagi.", ""
    raw = raw.decode("utf-8", "replace")
    status, msg = evaluate(code, raw, product)
    return status, msg, raw


class License:
    def __init__(self, product=PRODUCT, vendor_folder=VENDOR_FOLDER, salt=CHECKSUM_SALT):
        self.product = product.strip().lower()
        self.salt = salt
        self.vendor_dir = os.path.join(_app_data_dir(), vendor_folder)
        self.path = os.path.join(self.vendor_dir, f"{self.product}.license")
        self.lock = threading.Lock()
        self.device = self._device_id()
        self.status = UNLICENSED
        self.message = ""
        self.key = ""
        stored = self._read()
        if stored:
            self.key = stored["key"]
            if stored["revoked"]:
                self.status, self.message = REVOKED, stored["revokedReason"]
            else:
                self.status = ACTIVE

    @property
    def active(self):
        return self.status == ACTIVE

    def masked_key(self):
        return ("XXXX-XXXX-XXXX-" + self.key[-4:]) if len(self.key) >= 4 else ""

    def info(self):
        return {"status": self.status, "active": self.active, "message": self.message, "key": self.masked_key()}

    def activate(self, typed):
        key = (typed or "").strip().upper()
        with self.lock:
            if not key:
                self.message = "Masukkan license key terlebih dahulu."
                return self.info()
            before = self.status
            status, msg, raw = verify(key, self.device, self.product)
            if status == "valid":
                self._save(key, revoked=False, reason="", response=raw)
                self.key, self.status, self.message = key, ACTIVE, "License aktif. Terima kasih!"
            elif status == "invalid":
                # Hanya key yang SUDAH tersimpan di perangkat ini yang ditandai dicabut.
                if key == self.key and before != UNLICENSED:
                    self._save(key, revoked=True, reason=msg, response=raw)
                    self.status = REVOKED
                self.message = msg
            else:
                self.message = msg  # masalah jaringan: status tidak berubah
            return self.info()

    # ---- device ID ----

    def _device_id(self):
        raw = hardware_id()
        if not raw:
            f = os.path.join(self.vendor_dir, ".device-id")
            try:
                with open(f, encoding="utf-8") as fh:
                    rid = fh.read().strip()
            except OSError:
                rid = ""
            if len(rid) < 32:
                rid = secrets.token_hex(32)
                try:
                    os.makedirs(self.vendor_dir, exist_ok=True)
                    with open(f, "w", encoding="utf-8") as fh:
                        fh.write(rid)
                except OSError:
                    pass
            raw = "fallback:" + rid
        return _sha256_hex(raw)

    # ---- file license (format sama dengan KhinLicense.swift / khin-license Rust) ----

    def _checksum(self, key, device, last_verified, revoked, reason, response):
        text = "|".join([
            "v1", self.product, key, device, str(last_verified),
            "1" if revoked else "0", reason, response, self.salt,
        ])
        return _sha256_hex(text)

    def _read(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                j = json.load(f)
        except (OSError, ValueError):
            return None
        if not isinstance(j, dict) or j.get("format") != 1:
            return None

        def s(k):
            v = j.get(k)
            return v if isinstance(v, str) else ""

        try:
            last = int(s("lastVerified") or 0)
        except ValueError:
            last = 0
        stored = {
            "key": s("key"), "device": s("device"), "lastVerified": last,
            "revoked": j.get("revoked") is True, "revokedReason": s("revokedReason"),
            "serverResponse": s("serverResponse"),
        }
        check = self._checksum(stored["key"], stored["device"], last, stored["revoked"],
                               stored["revokedReason"], stored["serverResponse"])
        ok = (j.get("check") == check and s("product") == self.product
              and stored["device"] == self.device and stored["key"])
        return stored if ok else None

    def _save(self, key, revoked, reason, response):
        last = int(time.time() * 1000)
        j = {
            "format": 1,
            "product": self.product,
            "key": key,
            "device": self.device,
            "lastVerified": str(last),
            "revoked": revoked,
            "revokedReason": reason,
            "serverResponse": response,
            "check": self._checksum(key, self.device, last, revoked, reason, response),
        }
        try:
            os.makedirs(self.vendor_dir, exist_ok=True)
            tmp = os.path.join(self.vendor_dir, f".{self.product}.license.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(j, f, indent=2)
            os.replace(tmp, self.path)
        except OSError as err:
            print(f"License tidak bisa disimpan: {err}")


def read_clipboard():
    """Isi clipboard untuk tombol Tempel (WebView kadang menahan Cmd/Ctrl+V)."""
    try:
        if sys.platform == "darwin":
            return subprocess.run(["/usr/bin/pbpaste"], capture_output=True, text=True, timeout=3).stdout
        if sys.platform == "win32":
            return subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
                capture_output=True, text=True, timeout=5, creationflags=_hidden_window_flags(),
            ).stdout
    except Exception:
        pass
    return ""


if __name__ == "__main__":
    lic = License()
    if len(sys.argv) == 2:
        print(lic.activate(sys.argv[1]))
    else:
        print(lic.info(), lic.path)

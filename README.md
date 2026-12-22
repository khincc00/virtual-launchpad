# Virtual Launchpad untuk OBS

Launchpad virtual berbasis web untuk live stream. Pad bisa:

- ganti scene OBS
- mute / unmute input (Mic, Desktop Audio, dst.)
- start / stop stream dan rekam
- memutar efek suara (airhorn, applause, dst.)
- menjalankan urutan aksi (misal: pindah ke scene BRB, mute mic, tunggu 5 detik, lalu stop)
- memicu pad lewat keyboard
- menampilkan status live: badge LIVE/REC, timer, dan pad yang menyala sesuai kondisi OBS

## Struktur

| File          | Fungsi                                              |
| ------------- | --------------------------------------------------- |
| `index.html`  | Tampilan utama                                      |
| `styles.css`  | Styling (termasuk mode overlay)                     |
| `config.js`   | **Tempat kamu mengatur pad, scene, mic, dan suara** |
| `obs.js`      | Client OBS WebSocket v5 (auth, request, event)      |
| `app.js`      | Logika launchpad: trigger pad, aksi, sinkronisasi   |
| `server.py`   | Server lokal + pengirim MIDI ke port virtual        |
| `virtual_launchpad_obs.py` | Script OBS: menjalankan server dari dalam OBS |

## Setup

### 1. Aktifkan WebSocket di OBS

OBS 28 ke atas sudah punya WebSocket bawaan:

1. Buka **Tools → WebSocket Server Settings**
2. Centang **Enable WebSocket server**
3. Port default `4455`. Catat password jika Authentication diaktifkan, lalu isi di `config.js` (`obs.password`).

### 2. Jalankan server lokal

Jangan buka lewat `file://`. Jalankan server dari folder ini:

```bash
cd "/Users/khincc/Documents/WEBSITE BUILD/Virtual Launchpad"
python3 -m venv .venv                        # sekali saja
./.venv/bin/python -m pip install python-rtmidi   # sekali saja, untuk port MIDI
./.venv/bin/python server.py
```

Lalu buka <http://localhost:8080> di browser Mac. Tanpa `python-rtmidi` halaman tetap jalan, hanya MIDI yang tidak terkirim.

> Homebrew Python menolak `pip install` global (PEP 668), jadi library dipasang di virtualenv `.venv` di folder ini.

## Jalankan di Android

1. Pastikan Mac dan HP di Wi-Fi yang sama.
2. Di Mac, cek IP Wi-Fi: `ipconfig getifaddr en0`. Server juga menampilkan alamatnya saat dijalankan.
3. Di HP, buka Chrome dan kunjungi `http://<IP Mac>:8080`, misalnya `http://192.168.123.35:8080`.
4. Pastikan **OBS** di Mac sudah menjalankan WebSocket server (langkah 1 di atas). Launchpad di HP otomatis menyambung ke OBS di IP yang sama dengan halaman.
5. Jika HP tidak bisa membuka halaman, izinkan **Python** dan **OBS** di **System Settings → Network → Firewall** saat macOS menanyakannya.

> Browser Android membuka halaman lewat `http://` biasa, jadi autentikasi OBS memakai SHA-256 murni JavaScript. Hasilnya sama dengan `crypto.subtle`.

## MIDI untuk Advanced Scene Switcher

Setiap pad yang ditekan mengirim **MIDI Note On** ke port virtual bernama **Virtual Launchpad** di Mac. Port ini dibuat oleh `server.py` dan terbaca di OBS lewat plugin **Advanced Scene Switcher**.

- Nomor note = `baseNote` + urutan slot. Dengan `baseNote: 36`, pad pertama = note 36, pad kedua = note 37, dan seterusnya. Nomor ini tampil kecil di pojok kanan atas tiap pad (`MIDI 36`).
- Pesan dikirim saat pad dipicu, lalu Note Off menyusul 100 ms kemudian.
- Jika kamu mengubah urutan pad, nomor note ikut berubah. Catat ulang mapping di ASS setelah itu.

Cara memasangnya di ASS (OBS → **Tools → Advanced Scene Switcher**):

1. Buat macro baru, lalu tambahkan **Condition → MIDI**.
2. Pilih device **Virtual Launchpad**. Jika belum muncul, klik **Reconnect all MIDI devices**.
3. Klik **Start listening**, lalu tekan satu pad di HP. ASS akan mengisi tipe dan nomor note sendiri.
4. Pastikan tipenya **Note On** (Type) dan note sesuai pad. Lalu tambahkan **Action** yang diinginkan, misalnya **Scene → Be Right Back**.

Nomor awal bisa diganti lewat `midi.baseNote` di config.js, dan `midi.channel` menentukan channel MIDI (1–16).

### 3. Siapkan scene dan input di OBS

Nama scene dan input yang dipakai di `config.js` harus sama persis dengan nama di OBS (huruf besar/kecil berpengaruh).

### 4. Tambahkan file suara

Jika pad memakai suara, taruh file audio di folder `sounds/` (mis. `sounds/airhorn.mp3`). Format `mp3`, `wav`, atau `ogg` didukung browser.

## Install di Windows (sekali klik)

1. Buka folder `windows\` lalu klik dua kali **install.bat**.
2. Installer menyalin launchpad ke `%LOCALAPPDATA%\VirtualLaunchpad`, membuat `.venv`, dan memasang `python-rtmidi`. Butuh Python 3 dan internet. Jika Python belum ada, installer membuka halaman unduhnya.
3. Di OBS: **Tools → Scripts → Python Settings**, pilih folder **Python 3.11** (64-bit). OBS di Windows sering gagal memuat script dengan Python yang lebih baru.
4. Di OBS: **Tools → Scripts → +**, pilih `%LOCALAPPDATA%\VirtualLaunchpad\virtual_launchpad_obs.py`.
5. Untuk Advanced Scene Switcher, pasang **loopMIDI** dari <https://www.tobias-erichsen.de/software/loopmidi.html>, lalu buat port bernama persis **Virtual Launchpad**. Windows tidak bisa membuat port MIDI virtual sendiri, jadi `server.py` membuka port dari loopMIDI.

Hapus install: jalankan `install.bat -Uninstall` dari folder `windows\`.

> Mengubah `config.js` atau pad: edit di folder project ini, lalu jalankan install.bat lagi. Installer menimpa file di `%LOCALAPPDATA%\VirtualLaunchpad`.

## Pasang sebagai plugin OBS (script)

`virtual_launchpad_obs.py` membuat launchpad langsung bisa dipakai dari dalam OBS. Script ini yang menjalankan `server.py` otomatis, jadi tidak perlu membuka Terminal.

1. Siapkan `.venv` seperti di bagian **Setup** (langkah 2), termasuk `python-rtmidi`.
2. Di OBS buka **Tools → Scripts**. Jika belum, atur dulu **Python Settings** ke Python 3 yang terpasang di Mac (mis. `/opt/homebrew/bin/python3`). Script ini hanya memakai library standar.
3. Klik **+** lalu pilih `virtual_launchpad_obs.py` dari folder ini. Server langsung jalan. Log-nya ada di `server.log`.
4. Di panel script, klik **Tambah ke scene aktif (Browser Source)**. Launchpad versi overlay akan muncul di scene yang sedang aktif. Klik lagi tidak akan membuat duplikat.
5. Tombol **Buka launchpad di browser** dipakai untuk kontrol dari Mac. Kolom **Port server** mengganti port dan memulai ulang server.

Jika `server.py` sudah kamu jalankan manual di port yang sama, script memakai server itu dan tidak menjalankan yang kedua. Saat script dilepas atau OBS ditutup, server yang dijalankan script ikut berhenti.

> Ini script OBS, bukan plugin native (`.so`/`.plugin`). Tidak perlu compile dan tidak perlu SDK OBS. Script hanya bisa menampilkan tombol dan kolom di panel Scripts, jadi launchpad sendiri tetap ditampilkan lewat browser atau Browser Source.

**Alternatif tanpa script:** **Docks → Custom Browser Docks…**, isi nama dan URL `http://localhost:8080`, lalu launchpad tampil sebagai dock di dalam OBS. Server tetap harus berjalan lewat `server.py` atau app Mac.

## Pasang di OBS sebagai Browser Source

Ada dua cara:

**A. Tampil di layar stream (overlay)**
1. Tambah **Source → Browser**
2. URL: `http://localhost:8080/?overlay=1`
3. Lebar 1280, tinggi 720 (atau sesuai ukuran pad)
4. Centang **Shutdown source when not visible** dan **Refresh browser when scene becomes active** jika perlu

Mode `overlay` membuat latar transparan, menyembunyikan header, dan menonaktifkan klik/suara. Pad di overlay tetap menyala sesuai status OBS, jadi kontrol dilakukan dari tab launchpad utama.

**B. Kontrol dari layar lain**
Buka `http://localhost:8080` di browser atau jendela terpisah. Lalu capture jendelanya dengan **Window Capture** jika ingin ikut tampil di stream.

> Suara dari pad diputar di browser tempat launchpad dibuka. Jika ingin suara ikut masuk stream, gunakan **Window Capture** atau **Audio Output Capture** untuk browser tersebut, atau gunakan OBS Browser Source dan aktifkan **Control audio via OBS**.

## Mengatur pad

### Lewat halaman (cara utama)

1. Klik **✎ Edit pad** di bagian atas. Pad berubah menjadi mode edit.
2. Klik pad kosong (tanda `+`) atau pad yang sudah ada.
3. Isi **nama pad**, **tombol keyboard**, dan **warna**. Tambahkan aksi dengan memilih jenisnya lalu klik **+ Tambah aksi**. Urutan aksi bisa diatur dengan ↑ ↓, dan aksi bisa dihapus dengan ✕.
4. Klik **Simpan**. Hasilnya tersimpan otomatis di browser ini.
5. Klik **✓ Selesai edit** untuk kembali ke mode pakai.

Pad yang disimpan lewat halaman hanya ada di browser tempat kamu mengeditnya. Untuk memakainya di OBS overlay, atau menjadikannya permanen di `config.js`, klik **Ekspor / Impor**, salin isinya, lalu tempel sebagai nilai `pads` di `config.js`. **Reset ke config.js** mengembalikan pad ke isi `config.js`.

### Lewat config.js

Edit `config.js`. Setiap pad berisi:

```js
{
  label: "BRB",          // teks di pad
  key: "4",              // tombol keyboard
  color: "#f59e0b",      // warna pad
  confirm: true,         // opsional: minta konfirmasi sebelum jalan
  actions: [             // dijalankan berurutan
    { type: "scene", name: "Be Right Back" },
    { type: "mute", input: "Mic", value: true },
  ],
}
```

Jenis aksi:

| Aksi      | Contoh                                                                 |
| --------- | ---------------------------------------------------------------------- |
| `scene`   | `{ type: "scene", name: "Gameplay" }`                                  |
| `mute`    | `{ type: "mute", input: "Mic", value: true }` · `value: "toggle"`       |
| `stream`  | `{ type: "stream", value: "start" }` · `"stop"` · `"toggle"`           |
| `record`  | `{ type: "record", value: "toggle" }`                                  |
| `sound`   | `{ type: "sound", src: "sounds/applause.mp3", volume: 0.8 }`           |
| `wait`    | `{ type: "wait", ms: 3000 }`                                           |
| `request` | `{ type: "request", requestType: "GetVersion" }` (request OBS lain)    |

Pad dengan aksi `scene`, `mute`, `stream`, atau `record` akan menyala saat kondisinya sesuai dengan OBS.

Array `pads` di `config.js` dimulai kosong. Isi sendiri sesuai urutan (kiri ke kanan, atas ke bawah). Slot yang tidak diisi tampil sebagai pad kosong. Gunakan `null` untuk melewati satu slot.

## Keamanan live

- Untuk pad yang memulai atau menghentikan stream, tambahkan `confirm: true` agar tidak tertekan secara tidak sengaja.
- Jika sebuah pad gagal (mis. scene tidak ada), pesan error muncul di bawah layar.
- Jika koneksi OBS terputus, launchpad akan mencoba menyambung ulang setiap 3 detik. Jika password salah, percobaan berhenti dan status menunjukkan "Password OBS salah".

## Ide pengembangan lanjutan

- Simpan konfigurasi pad di localStorage atau file JSON agar bisa diedit dari UI
- Tambah halaman multi-"bank" (kumpulan pad berbeda per acara)
- Trigger pad dari Stream Deck atau MIDI controller (Web MIDI API)
- Sinkronisasi trigger antar-perangkat lewat WebSocket server sendiri

## App terpisah

### App Mac (`dist/Virtual Launchpad.app` + `VirtualLaunchpad-Mac.dmg`)

Sistemnya sama dengan versi Windows (`mac/launcher.py` = `windows/launcher.py`): server launchpad, port MIDI
"Virtual Launchpad" (port virtual, tanpa loopMIDI), dan jendela launchpad sendiri (pywebview).

```bash
./mac/build.sh          # membuat dist/Virtual Launchpad.app dan dist/VirtualLaunchpad-Mac.dmg
```

`build.sh` membuat `.venv` sendiri bila belum ada, dan menolak build kalau `config.js` berisi password OBS.

| | Windows | Mac |
|---|---|---|
| Data (pads.json) | `%LOCALAPPDATA%\VirtualLaunchpad` | `~/Library/Application Support/VirtualLaunchpad` |
| Suara tambahan | `...\VirtualLaunchpad\sounds` | `.../VirtualLaunchpad/sounds` |
| Log | `%LOCALAPPDATA%\VirtualLaunchpad\launcher.log` | `~/Library/Logs/VirtualLaunchpad/launcher.log` |
| License | `%APPDATA%\Virtual Launchpad\virtuallaunchpad.license` | `~/Library/Application Support/Virtual Launchpad/virtuallaunchpad.license` |

### License (Windows dan Mac)

Aplikasi Windows dan Mac memakai server `https://license.khincreator.com` (slug produk `virtuallaunchpad`, kode di `license.py`).

- Saat pertama dibuka muncul layar **Aktifkan Virtual Launchpad** (tombol Tempel, Aktifkan, Nanti).
  Selama belum aktif, pad, MIDI, suara, edit pad, dan upload terkunci. Tampilan tetap bisa dilihat.
- 1 key untuk 1 komputer. Butuh internet sekali saja; setelah itu bisa offline.
- HP tidak bisa mengaktifkan. Kalau PC/Mac belum aktif, HP menampilkan pesan untuk mengaktifkan di PC/Mac.
- Pindah komputer: reset key di panel admin, lalu aktivasi lagi.
- `server.py` yang dijalankan langsung (mode developer) tidak memakai license.

### Password OBS

Password OBS tidak lagi perlu ditulis di `config.js`. Kalau OBS menolak password, halaman menampilkan tombol
**Isi password OBS**. Password disimpan di perangkat itu saja (localStorage), jadi tidak ikut dibundel ke exe/DMG.

### APK Android (`android/`)

Membungkus launchpad dalam aplikasi. File web disalin dari folder ini saat build.

```bash
cd android
JAVA_HOME=/opt/homebrew/opt/openjdk@17 ANDROID_HOME=/opt/homebrew/share/android-commandlinetools ./gradlew assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Aplikasi di HP menyambung ke `127.0.0.1` di HP. Lewat USB, alamat itu diteruskan ke Mac:

```bash
adb reverse tcp:4455 tcp:4455   # OBS WebSocket
adb reverse tcp:8080 tcp:8080   # server MIDI (app Mac harus berjalan)
```

Alamat ini diatur di `MainActivity.kt`. Jika router sudah mengizinkan Wi-Fi antar-perangkat, ganti `obsUrl` dan `midiUrl` ke IP Mac.

## App Mac native (disarankan untuk suara)

`mac-native/` berisi aplikasi SwiftUI. Pengaturan slot dan suara dilakukan di Mac, lalu HP cukup tersambung lewat Bluetooth MIDI.

```bash
./mac-native/build.sh   # membuat /Applications/Virtual Launchpad Native.app
```

1. Buka **Virtual Launchpad Native.app**.
2. Klik slot (1–32). Di panel kanan, isi nama lalu klik **Pilih suara…**. File disalin ke `~/Library/Application Support/VirtualLaunchpad/sounds/`.
3. Klik **Tes** untuk mencoba suaranya.
4. Di Mac, sambungkan HP lewat **Audio MIDI Setup → Bluetooth**. Setelah tersambung, app membaca Note On dari HP dan memutar suara sesuai nomor note: note 36 = slot 1, note 67 = slot 32.

App ini menggantikan soundboard versi Python (`mac/`). `server.py` hanya diperlukan kalau kamu ingin membuka halaman launchpad di browser Mac.

// Konfigurasi Virtual Launchpad. Edit file ini sesuai setup kamu.
// Cara termudah: pakai tombol "Edit pad" di halaman, lalu "Ekspor / Impor" untuk menyalin hasilnya ke sini.
//
// pads     : urutan row-by-row (kiri ke kanan, atas ke bawah). null = pad kosong.
// key      : tombol keyboard untuk memicu pad ini.
// confirm  : true = minta konfirmasi sebelum dijalankan (aman untuk GO LIVE / STOP).
// actions  : daftar aksi yang dijalankan berurutan.
//
// Jenis aksi:
//   { type: "scene", name: "Gameplay" }
//   { type: "mute", input: "Mic", value: true | false | "toggle" }
//   { type: "stream", value: "start" | "stop" | "toggle" }
//   { type: "record", value: "start" | "stop" | "toggle" }
//   { type: "sound", src: "sounds/airhorn.mp3", volume: 0.8 }
//   { type: "wait", ms: 2000 }
//   { type: "request", requestType: "GetVersion", requestData: {} }  // request OBS WebSocket apa pun

window.LAUNCHPAD_CONFIG = {
  obs: {
    url: "", // kosong = ws://<host halaman>:4455, jadi aman dibuka dari Android lewat IP Mac
    password: "", // isi jika Authentication di OBS diaktifkan
  },
  // Setiap pad yang ditekan mengirim MIDI Note On ke port "Virtual Launchpad".
  // Nomor note = baseNote + urutan slot (slot 1 = baseNote, slot 2 = baseNote + 1, dst).
  midi: {
    enabled: true,
    baseNote: 36,
    channel: 1,
    endpoint: "/midi", // server.py yang meneruskan ke port MIDI virtual
  },
  grid: { cols: 8, rows: 4 },

  // 32 pad (8×4), tanpa aksi: HP hanya mengirim MIDI note 36–67 ke Mac.
  // Aksi, suara, dan nama slot diatur di app Mac (Virtual Launchpad Native).
  pads: Array.from({ length: 32 }, (_, i) => ({
    label: `Slot ${i + 1}`,
    color: "#334155",
    actions: [],
  })),
};

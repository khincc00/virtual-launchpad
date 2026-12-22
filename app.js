(function () {
  const cfg = window.LAUNCHPAD_CONFIG;
  const params = new URLSearchParams(location.search);
  const overlay = params.has("overlay"); // mode tampilan saja untuk OBS Browser Source
  const { cols, rows } = cfg.grid;
  const TOTAL = cols * rows;
  const STORAGE_KEY = "launchpad.pads.v1";
  const $ = (id) => document.getElementById(id);

  const state = {
    scene: null,
    muted: {},
    streaming: false,
    recording: false,
    streamStart: null,
  };

  const padEls = [];
  const runningPads = new Set();
  const playingSounds = new Set();
  const modal = $("modal");
  let editMode = false;
  let keyMap = {};
  let pads = loadPads();

  if (overlay) document.body.classList.add("overlay");

  // ---------- Definisi jenis aksi (dipakai editor) ----------
  const ACTION_TYPES = {
    scene: {
      label: "Pindah scene",
      make: () => ({ type: "scene", name: "" }),
      fields: [{ key: "name", label: "Nama scene di OBS", kind: "text" }],
    },
    mute: {
      label: "Mute / unmute",
      make: () => ({ type: "mute", input: "", value: "toggle" }),
      fields: [
        { key: "input", label: "Nama input (mic/audio)", kind: "text" },
        {
          key: "value",
          label: "Aksi",
          kind: "select",
          options: [["toggle", "Toggle"], ["true", "Mute"], ["false", "Unmute"]],
          map: { true: true, false: false },
        },
      ],
    },
    stream: {
      label: "Stream",
      make: () => ({ type: "stream", value: "toggle" }),
      fields: [
        {
          key: "value",
          label: "Aksi",
          kind: "select",
          options: [["toggle", "Toggle"], ["start", "Mulai"], ["stop", "Berhenti"]],
        },
      ],
    },
    record: {
      label: "Rekam",
      make: () => ({ type: "record", value: "toggle" }),
      fields: [
        {
          key: "value",
          label: "Aksi",
          kind: "select",
          options: [["toggle", "Toggle"], ["start", "Mulai"], ["stop", "Berhenti"]],
        },
      ],
    },
    sound: {
      label: "Putar suara",
      make: () => ({ type: "sound", src: "sounds/", volume: 1 }),
      fields: [
        { key: "src", label: "File suara", kind: "upload" },
        { key: "volume", label: "Volume (0–1)", kind: "number", step: 0.05, min: 0, max: 1 },
      ],
    },
    wait: {
      label: "Tunggu",
      make: () => ({ type: "wait", ms: 1000 }),
      fields: [{ key: "ms", label: "Durasi (ms)", kind: "number", step: 100, min: 0 }],
    },
    request: {
      label: "Request OBS lain",
      make: () => ({ type: "request", requestType: "" }),
      fields: [{ key: "requestType", label: "requestType (mis. GetVersion)", kind: "text" }],
    },
  };

  // ---------- Data pad & penyimpanan ----------
  function normalizePads(list) {
    return Array.from({ length: TOTAL }, (_, i) => list[i] || null);
  }

  function normalizeDraft(p) {
    return {
      label: p.label || "",
      key: p.key || "",
      color: p.color || "#64748b",
      confirm: !!p.confirm,
      actions: Array.isArray(p.actions) ? JSON.parse(JSON.stringify(p.actions)) : [],
    };
  }

  function fromList(list) {
    return normalizePads(list.map((p) => (p ? normalizeDraft(p) : null)));
  }

  function loadPads() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY));
      if (Array.isArray(saved)) return fromList(saved);
    } catch (_) {
      // localStorage tidak tersedia atau rusak: pakai config.js
    }
    return fromList(cfg.pads);
  }

  function savePads() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(pads));
    } catch (_) {
      toast("Gagal menyimpan pad di browser", true);
    }
    pushPadsToServer(); // supaya HP dan PC memakai pad yang sama
  }

  // Pad disimpan di PC (pads.json) lewat server, jadi HP dan PC melihat pad yang sama.
  async function pushPadsToServer() {
    try {
      const res = await fetch("pads", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(pads),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
    } catch (err) {
      toast(`Pad belum tersimpan di PC: ${err.message}`, true);
    }
  }

  // Dipanggil sekali saat halaman dibuka. Kalau PC punya pad, pakai itu.
  // Kalau PC belum punya pad, kirim pad lokal (hanya kalau pernah diedit di perangkat ini).
  async function loadPadsFromServer() {
    try {
      const res = await fetch("pads", { cache: "no-store" });
      if (res.status === 404) {
        if (localStorage.getItem(STORAGE_KEY)) await pushPadsToServer();
        return;
      }
      if (!res.ok) return;
      const list = await res.json();
      if (!Array.isArray(list)) return;
      pads = fromList(list);
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(pads)); } catch (_) {}
      buildKeyMap();
      renderGrid();
    } catch (_) {
      // server tidak bisa dihubungi (mis. dibuka dari file): tetap pakai pad lokal
    }
  }

  function commitPads() {
    savePads();
    buildKeyMap();
    renderGrid();
  }

  function cleanAction(a) {
    const out = {};
    for (const [k, v] of Object.entries(a)) out[k] = typeof v === "string" ? v.trim() : v;
    return out;
  }

  function cleanPad(d) {
    const out = { label: d.label.trim() };
    const key = d.key.trim().toLowerCase();
    if (key) out.key = key;
    out.color = d.color;
    if (d.confirm) out.confirm = true;
    out.actions = d.actions.map(cleanAction);
    return out;
  }

  const filled = (s) => typeof s === "string" && s.trim() !== "";

  function validateAction(a) {
    if (!a || typeof a !== "object" || !ACTION_TYPES[a.type]) return "Jenis aksi tidak dikenal";
    switch (a.type) {
      case "scene":
        return filled(a.name) ? null : "Nama scene wajib diisi";
      case "mute":
        return filled(a.input) ? null : "Nama input mute wajib diisi";
      case "sound":
        if (!filled(a.src)) return "Path file suara wajib diisi";
        return Number.isFinite(a.volume) && a.volume >= 0 && a.volume <= 1 ? null : "Volume harus angka 0–1";
      case "wait":
        return Number.isFinite(a.ms) && a.ms >= 0 ? null : "Durasi tunggu harus angka";
      case "request":
        return filled(a.requestType) ? null : "requestType wajib diisi";
      default:
        return null;
    }
  }

  function validatePad(list, i, d) {
    if (!d.label.trim()) return "Nama pad wajib diisi";
    const key = d.key.trim().toLowerCase();
    if (key && key.length !== 1) return "Tombol keyboard harus 1 karakter";
    if (key) {
      const j = list.findIndex((p, idx) => idx !== i && p && p.key && p.key.toLowerCase() === key);
      if (j >= 0) return `Tombol "${key.toUpperCase()}" sudah dipakai pad "${list[j].label}"`;
    }
    if (!d.actions.length) return "Tambahkan minimal satu aksi";
    for (const a of d.actions) {
      const err = validateAction(a);
      if (err) return err;
    }
    return null;
  }

  // ---------- Grid ----------
  const grid = $("grid");
  grid.style.setProperty("--cols", cols);

  for (let i = 0; i < TOTAL; i++) {
    const el = document.createElement("button");
    el.type = "button";
    el.addEventListener("click", () => onPadClick(i));
    padEls.push(el);
    grid.appendChild(el);
  }

  function renderPad(i) {
    const pad = pads[i];
    const el = padEls[i];
    el.className = "pad";
    el.style.removeProperty("--c");

    if (!pad) {
      el.classList.add("empty");
      el.disabled = !editMode;
      el.innerHTML = editMode ? '<span class="label">+</span>' : "";
      return;
    }

    el.disabled = false;
    el.style.setProperty("--c", pad.color || "#64748b");
    el.innerHTML = '<span class="label"></span><span class="key"></span><span class="midi"></span>';
    el.querySelector(".label").textContent = pad.label || "";
    el.querySelector(".key").textContent = pad.key ? pad.key.toUpperCase() : "";
    el.querySelector(".midi").textContent = cfg.midi && cfg.midi.enabled ? `MIDI ${midiNote(i)}` : "";
    el.classList.toggle("active", isActive(pad));
  }

  function renderGrid() {
    for (let i = 0; i < TOTAL; i++) renderPad(i);
  }

  function onPadClick(i) {
    if (editMode) openEditor(i);
    else trigger(i);
  }

  // ---------- Mode edit ----------
  $("btn-edit").addEventListener("click", () => setEditMode(!editMode));

  function setEditMode(on) {
    if (on && !licenseActive()) return openLicenseScreen();
    editMode = on;
    document.body.classList.toggle("editing", on);
    const btn = $("btn-edit");
    btn.classList.toggle("active", on);
    btn.textContent = on ? "✓ Selesai edit" : "✎ Edit pad";
    renderGrid();
  }

  $("btn-io").addEventListener("click", openIO);

  // ---------- Keyboard ----------
  function buildKeyMap() {
    keyMap = {};
    pads.forEach((pad, i) => {
      if (pad && pad.key) keyMap[pad.key.toLowerCase()] = i;
    });
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !modal.hidden) return closeModal();
    if (licenseScreenOpen()) return;
    if (overlay || editMode || !modal.hidden || e.repeat || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.target.matches && e.target.matches("input, textarea, select")) return;
    const i = keyMap[e.key.toLowerCase()];
    if (i !== undefined) {
      e.preventDefault();
      trigger(i);
    }
  });

  // ---------- OBS ----------
  // Host OBS = host halaman ini: localhost di Mac, IP Mac saat dibuka dari Android
  function defaultObsUrl() {
    const host = location.hostname === "localhost" ? "127.0.0.1" : location.hostname;
    return `ws://${host}:4455`;
  }

  // Di APK, host diisi oleh MainActivity lewat window.LAUNCHPAD_HOST (lihat android/)
  const nativeHost = window.LAUNCHPAD_HOST || {};

  // Password OBS diisi lewat halaman dan disimpan di perangkat ini, jadi tidak ikut dibundel di aplikasi.
  const OBS_PASSWORD_KEY = "launchpad.obsPassword";
  function storedObsPassword() {
    try {
      return localStorage.getItem(OBS_PASSWORD_KEY);
    } catch (_) {
      return null;
    }
  }

  const obs = new ObsClient({
    url: cfg.obs.url || nativeHost.obs || defaultObsUrl(),
    password: storedObsPassword() ?? cfg.obs.password,
    onStatus: setStatus,
    onEvent: handleEvent,
  });

  function setStatus(s, msg) {
    const labels = {
      connecting: "Menghubungkan…",
      connected: "Terhubung ke OBS",
      disconnected: "Terputus, mencoba lagi…",
      auth: "Password OBS salah",
      error: msg || "Error",
    };
    $("conn").className = "dot " + s;
    $("conn-text").textContent = labels[s] || s;
    $("btn-obs-password").hidden = s !== "auth";
    if (s === "connected") refresh();
    if (s === "auth" && !overlay && modal.hidden && !licenseScreenOpen()) openObsPassword();
  }

  function setObsPassword(pw) {
    try {
      localStorage.setItem(OBS_PASSWORD_KEY, pw);
    } catch (_) {}
    obs.password = pw;
    if (obs.ws) {
      obs.ws.onclose = null; // jangan memicu retry dari koneksi lama
      try {
        obs.ws.close();
      } catch (_) {}
    }
    obs.ready = false;
    obs.connect();
  }

  function openObsPassword() {
    const input = h("input", { type: "password", value: obs.password || "", autocomplete: "off" });
    const save = () => {
      setObsPassword(input.value);
      closeModal();
    };
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") save();
    });
    openModal(h("div", { class: "sheet narrow" },
      h("h3", { text: "Password OBS WebSocket" }),
      h("p", { class: "hint", text: "Isi password dari OBS → Tools → WebSocket Server Settings → Show Connect Info. Kosongkan jika Authentication tidak diaktifkan. Password disimpan di perangkat ini saja." }),
      field("Password", input),
      h("div", { class: "sheet-footer" },
        h("span", { class: "grow" }),
        h("button", { type: "button", class: "btn", onclick: closeModal }, "Batal"),
        h("button", { type: "button", class: "btn primary", onclick: save }, "Simpan & sambungkan")
      )
    ));
    input.focus();
  }

  $("btn-obs-password").addEventListener("click", openObsPassword);

  function handleEvent(type, data) {
    switch (type) {
      case "CurrentProgramSceneChanged":
        state.scene = data.sceneName;
        break;
      case "InputMuteStateChanged":
        state.muted[data.inputName] = data.inputMuted;
        break;
      case "StreamStateChanged":
        setStreaming(data.outputActive);
        break;
      case "RecordStateChanged":
        state.recording = data.outputActive;
        break;
    }
    render();
  }

  // Ambil kondisi awal dari OBS, supaya tampilan langsung sinkron
  async function refresh() {
    try {
      const [scene, stream, record] = await Promise.all([
        obs.request("GetCurrentProgramScene"),
        obs.request("GetStreamStatus"),
        obs.request("GetRecordStatus"),
      ]);
      state.scene = scene.currentProgramSceneName;
      setStreaming(stream.outputActive);
      state.recording = record.outputActive;

      const inputs = new Set();
      pads.forEach((pad) => {
        if (!pad) return;
        pad.actions.forEach((a) => a.type === "mute" && inputs.add(a.input));
      });
      await Promise.all(
        [...inputs].map((name) =>
          obs.request("GetInputMute", { inputName: name })
            .then((r) => { state.muted[name] = r.inputMuted; })
            .catch(() => {}) // input tidak ada di OBS, abaikan
        )
      );
      render();
    } catch (err) {
      toast(err.message, true);
    }
  }

  function setStreaming(on) {
    state.streaming = on;
    state.streamStart = on ? state.streamStart || Date.now() : null;
    $("live-badge").textContent = on ? "LIVE" : "OFFLINE";
    $("live-badge").classList.toggle("on", on);
    updateTimer();
  }

  // ---------- Trigger & aksi ----------
  async function trigger(i) {
    const pad = pads[i];
    if (!pad || overlay || runningPads.has(i)) return;
    if (!licenseActive()) return openLicenseScreen();
    if (pad.confirm && !confirm(`Jalankan "${pad.label}"?`)) return;

    flash(i);
    sendMidi(i);
    runningPads.add(i);
    try {
      for (const action of pad.actions) {
        await runAction(action);
      }
    } catch (err) {
      toast(`${pad.label}: ${err.message}`, true);
    } finally {
      runningPads.delete(i);
    }
  }

  // ---------- MIDI ----------
  // Note dikirim ke server.py, lalu diteruskan ke port MIDI virtual yang dibaca Advanced Scene Switcher
  function midiNote(i) {
    return cfg.midi.baseNote + i;
  }

  function sendMidi(i) {
    const m = cfg.midi;
    if (!m || !m.enabled) return;
    // Di APK, MIDI dikirim langsung dari HP lewat Bluetooth
    if (window.NativeMidi) {
      if (!window.NativeMidi.sendNote(midiNote(i), 127, m.channel, 100)) {
        toast("Mac belum tersambung ke Bluetooth MIDI", true);
      }
      return;
    }
    fetch(nativeHost.midi || m.endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ note: midiNote(i), velocity: 127, channel: m.channel, duration: 100 }),
    })
      .then((res) => {
        if (!res.ok) throw new Error(res.statusText);
      })
      .catch(() => toast("MIDI tidak terkirim. Jalankan server.py di Mac", true));
  }

  async function runAction(a) {
    switch (a.type) {
      case "scene":
        return obs.request("SetCurrentProgramScene", { sceneName: a.name });

      case "mute":
        if (a.value === "toggle") {
          return obs.request("ToggleInputMute", { inputName: a.input });
        }
        return obs.request("SetInputMute", { inputName: a.input, inputMuted: !!a.value });

      case "stream": {
        const req = { start: "StartStream", stop: "StopStream", toggle: "ToggleStream" }[a.value || "toggle"];
        return obs.request(req);
      }

      case "record": {
        const req = { start: "StartRecord", stop: "StopRecord", toggle: "ToggleRecord" }[a.value || "toggle"];
        return obs.request(req);
      }

      case "sound":
        return playSound(a);

      case "wait":
        return new Promise((resolve) => setTimeout(resolve, a.ms || 0));

      case "request":
        return obs.request(a.requestType, a.requestData || {});

      default:
        throw new Error(`Aksi tidak dikenal: ${a.type}`);
    }
  }

  // Mengunggah file suara ke server launchpad. Mengembalikan path "sounds/..." atau null kalau gagal.
  async function uploadSound(file) {
    try {
      const res = await fetch("upload-sound?name=" + encodeURIComponent(file.name), {
        method: "POST",
        headers: { "Content-Type": "application/octet-stream" },
        body: file,
      });
      if (!res.ok) throw new Error((await res.text()) || `HTTP ${res.status}`);
      const data = await res.json();
      toast(`Suara diunggah: ${data.src}`);
      return data.src;
    } catch (err) {
      toast(`Upload gagal: ${err.message}`, true);
      return null;
    }
  }

  // Suara hanya diputar di halaman yang dibuka di PC. Dari HP, pad mengirim perintah ke PC lewat server,
  // lalu PC yang memutar suara, jadi keluarnya dari speaker PC.
  const isPcPage = location.hostname === "localhost" || location.hostname === "127.0.0.1";

  function sendPlayCommand(body) {
    fetch("play", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).catch(() => toast("Gagal mengirim suara ke PC", true));
  }

  function playSound(a) {
    if (!isPcPage) {
      sendPlayCommand({ src: a.src, volume: a.volume ?? 1 });
      return Promise.resolve();
    }
    return playLocal(a);
  }

  function playLocal(a) {
    const audio = new Audio(a.src);
    audio.volume = a.volume ?? 1;
    playingSounds.add(audio);
    audio.onended = () => playingSounds.delete(audio);
    audio.onerror = () => {
      playingSounds.delete(audio);
      toast(`File suara tidak ditemukan: ${a.src}`, true);
    };
    return audio.play().catch(() => {}); // error sudah ditangani onerror
  }

  function stopLocal() {
    playingSounds.forEach((audio) => audio.pause());
    playingSounds.clear();
  }

  // Di PC: terima perintah suara dari HP lewat server
  if (isPcPage && "EventSource" in window) {
    const events = new EventSource("events");
    events.onmessage = (ev) => {
      let msg;
      try { msg = JSON.parse(ev.data); } catch (_) { return; }
      if (msg.action === "play") playLocal(msg);
      else if (msg.action === "stop") stopLocal();
    };
  }

  $("btn-stop-sounds").addEventListener("click", () => {
    stopLocal();
    sendPlayCommand({ action: "stop" }); // hentikan juga suara yang diputar dari HP
  });

  // ---------- Tampilan ----------
  // Pad menyala jika semua aksi "berbasis status" sesuai kondisi OBS saat ini.
  function actionMatches(a) {
    switch (a.type) {
      case "scene":
        return state.scene === a.name;
      case "mute": {
        const wantMuted = a.value === "toggle" ? true : !!a.value;
        return !!state.muted[a.input] === wantMuted;
      }
      case "stream":
        return state.streaming === (a.value !== "stop");
      case "record":
        return state.recording === (a.value !== "stop");
      default:
        return null; // tidak punya status
    }
  }

  function isActive(pad) {
    const checks = pad.actions.map(actionMatches).filter((r) => r !== null);
    return checks.length > 0 && checks.every(Boolean);
  }

  function render() {
    pads.forEach((pad, i) => {
      if (pad) padEls[i].classList.toggle("active", isActive(pad));
    });
    $("rec-badge").classList.toggle("on", state.recording);
  }

  function flash(i) {
    const el = padEls[i];
    el.classList.add("flash");
    setTimeout(() => el.classList.remove("flash"), 150);
  }

  let timerId = null;
  function updateTimer() {
    clearInterval(timerId);
    const tick = () => {
      if (!state.streamStart) {
        $("timer").textContent = "";
        return;
      }
      const s = Math.floor((Date.now() - state.streamStart) / 1000);
      const pad2 = (n) => String(n).padStart(2, "0");
      $("timer").textContent = `${pad2(Math.floor(s / 3600))}:${pad2(Math.floor(s / 60) % 60)}:${pad2(s % 60)}`;
    };
    tick();
    if (state.streamStart) timerId = setInterval(tick, 1000);
  }

  let toastTimer = null;
  function toast(msg, isError) {
    const t = $("toast");
    t.textContent = msg;
    t.className = "show" + (isError ? " error" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (t.className = ""), 3500);
  }

  // ---------- Modal: helper ----------
  // h("tag", { class, text, onclick, value, checked, disabled, ... }, ...children)
  function h(tag, props = {}, ...kids) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = v;
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else if (typeof v === "boolean" || k === "value" || k === "spellcheck") node[k] = v;
      else node.setAttribute(k, v);
    }
    node.append(...kids.flat().filter((c) => c != null && c !== false));
    return node;
  }

  function field(label, input) {
    return h("label", { class: "field" }, h("span", { text: label }), input);
  }

  function openModal(node) {
    modal.replaceChildren(node);
    modal.hidden = false;
  }

  function closeModal() {
    modal.hidden = true;
    modal.replaceChildren();
  }

  modal.addEventListener("click", (e) => {
    if (e.target === modal) closeModal();
  });

  // ---------- Modal: editor pad ----------
  function openEditor(i) {
    const draft = normalizeDraft(pads[i] || { color: "#3b82f6" });
    const errEl = h("div", { class: "form-error" });
    const listEl = h("div", { class: "action-list" });

    const labelIn = h("input", { type: "text", maxlength: "20", placeholder: "mis. BRB", value: draft.label,
      oninput: () => (draft.label = labelIn.value) });
    const keyIn = h("input", { type: "text", maxlength: "1", placeholder: "mis. 4", value: draft.key,
      oninput: () => (draft.key = keyIn.value) });
    const colorIn = h("input", { type: "color", value: draft.color, oninput: () => (draft.color = colorIn.value) });
    const confirmIn = h("input", { type: "checkbox", checked: draft.confirm,
      onchange: () => (draft.confirm = confirmIn.checked) });

    const typeSel = h("select", {}, ...Object.entries(ACTION_TYPES).map(([k, d]) => h("option", { value: k, text: d.label })));

    function fieldInput(f, a) {
      let input;
      if (f.kind === "upload") {
        // Pilih file dari perangkat ini, lalu diunggah ke server dan path-nya diisi otomatis
        const pathIn = h("input", { type: "text", value: a[f.key] ?? "", placeholder: "sounds/nama-file.mp3" });
        pathIn.addEventListener("input", () => (a[f.key] = pathIn.value));
        const picker = h("input", { type: "file", accept: "audio/*" });
        picker.addEventListener("change", async () => {
          const file = picker.files && picker.files[0];
          if (!file) return;
          const src = await uploadSound(file);
          if (src) {
            a[f.key] = src;
            pathIn.value = src;
          }
          picker.value = "";
        });
        return field(f.label, h("div", {}, pathIn, picker));
      }
      if (f.kind === "select") {
        input = h("select", {}, ...f.options.map(([v, t]) => h("option", { value: v, text: t })));
        input.value = String(a[f.key]);
      } else {
        input = h("input", { type: f.kind === "number" ? "number" : "text", step: f.step || "any" });
        if (f.min != null) input.min = f.min;
        if (f.max != null) input.max = f.max;
        input.value = a[f.key] ?? "";
      }
      input.addEventListener("input", () => {
        a[f.key] = readValue(f, input);
      });
      return field(f.label, input);
    }

    function readValue(f, input) {
      if (f.kind === "number") return input.value === "" ? "" : Number(input.value);
      if (f.kind === "select") return f.map && input.value in f.map ? f.map[input.value] : input.value;
      return input.value;
    }

    function move(idx, dir) {
      const j = idx + dir;
      if (j < 0 || j >= draft.actions.length) return;
      [draft.actions[idx], draft.actions[j]] = [draft.actions[j], draft.actions[idx]];
      renderActions();
    }

    function removeAt(idx) {
      draft.actions.splice(idx, 1);
      renderActions();
    }

    function actionRow(a, idx) {
      const def = ACTION_TYPES[a.type];
      return h("div", { class: "action-row" },
        h("div", { class: "action-head" },
          h("strong", { text: `${idx + 1}. ${def ? def.label : a.type}` }),
          h("span", { class: "grow" }),
          h("button", { type: "button", class: "mini", title: "Naik", disabled: idx === 0, onclick: () => move(idx, -1) }, "↑"),
          h("button", { type: "button", class: "mini", title: "Turun", disabled: idx === draft.actions.length - 1, onclick: () => move(idx, 1) }, "↓"),
          h("button", { type: "button", class: "mini danger", title: "Hapus", onclick: () => removeAt(idx) }, "✕")
        ),
        h("div", { class: "action-fields" }, ...(def ? def.fields.map((f) => fieldInput(f, a)) : []))
      );
    }

    function renderActions() {
      listEl.replaceChildren(
        ...(draft.actions.length
          ? draft.actions.map((a, idx) => actionRow(a, idx))
          : [h("p", { class: "hint", text: "Belum ada aksi. Pilih jenis aksi di bawah lalu klik Tambah." })])
      );
    }

    const addBtn = h("button", { type: "button", class: "btn", onclick: () => {
      draft.actions.push(ACTION_TYPES[typeSel.value].make());
      renderActions();
    } }, "+ Tambah aksi");

    const saveBtn = h("button", { type: "button", class: "btn primary", onclick: () => {
      const err = validatePad(pads, i, draft);
      if (err) {
        errEl.textContent = err;
        return;
      }
      pads[i] = cleanPad(draft);
      commitPads();
      closeModal();
      toast("Pad disimpan");
    } }, "Simpan");

    const cancelBtn = h("button", { type: "button", class: "btn", onclick: closeModal }, "Batal");

    const delBtn = pads[i]
      ? h("button", { type: "button", class: "btn danger", onclick: () => {
          pads[i] = null;
          commitPads();
          closeModal();
          toast("Pad dihapus");
        } }, "Hapus pad")
      : h("span", { class: "grow" });

    openModal(h("div", { class: "sheet", role: "dialog", "aria-label": `Edit pad ${i + 1}` },
      h("h3", { text: `Edit pad ${i + 1}` }),
      h("div", { class: "form-grid" },
        field("Nama pad", labelIn),
        field("Tombol keyboard (1 huruf/angka)", keyIn),
        field("Warna", colorIn)),
      h("label", { class: "check" }, confirmIn, h("span", { text: " Minta konfirmasi sebelum jalan" })),
      h("h4", { text: "Aksi (dijalankan berurutan)" }),
      listEl,
      h("div", { class: "add-row" }, typeSel, addBtn),
      errEl,
      h("div", { class: "sheet-footer" }, delBtn, cancelBtn, saveBtn)
    ));
    renderActions();
  }

  // ---------- Modal: ekspor / impor ----------
  function exportPads() {
    const list = pads.map((p) => (p ? cleanPad(normalizeDraft(p)) : null));
    while (list.length && list[list.length - 1] === null) list.pop();
    return JSON.stringify(list, null, 2);
  }

  function importPads(text) {
    const cleaned = text.trim().replace(/^pads\s*:\s*/, "").replace(/[,;]\s*$/, "");
    let list;
    try {
      list = JSON.parse(cleaned);
    } catch (_) {
      throw new Error("Format tidak valid. Isinya harus JSON array, mis. [ ... ]");
    }
    if (!Array.isArray(list)) throw new Error("Isinya harus berupa array [ ... ]");
    if (list.length > TOTAL) throw new Error(`Maksimal ${TOTAL} slot (grid ${cols}×${rows})`);

    const drafts = normalizePads(list.map((p) => (p ? normalizeDraft(p) : null)));
    drafts.forEach((d, i) => {
      if (!d) return;
      const err = validatePad(drafts, i, d);
      if (err) throw new Error(`Slot ${i + 1}: ${err}`);
    });

    pads = drafts.map((d) => (d ? cleanPad(d) : null));
    commitPads();
    closeModal();
    toast("Pad berhasil diimpor");
  }

  async function copyToClipboard(text) {
    try {
      await navigator.clipboard.writeText(text);
    } catch (_) {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.append(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    toast("Disalin ke clipboard");
  }

  function openIO() {
    const ta = h("textarea", { class: "io-text", rows: "14", spellcheck: false });
    ta.value = exportPads();
    const errEl = h("div", { class: "form-error" });

    openModal(h("div", { class: "sheet", role: "dialog", "aria-label": "Ekspor dan impor pad" },
      h("h3", { text: "Ekspor / Impor pad" }),
      h("p", { class: "hint", text:
        "Pad tersimpan otomatis di browser ini. Untuk memakainya di OBS overlay (Browser Source punya penyimpanannya sendiri) " +
        "atau menjadikannya permanen, salin isi di bawah lalu tempel sebagai nilai `pads` di config.js." }),
      ta,
      errEl,
      h("div", { class: "sheet-footer" },
        h("button", { type: "button", class: "btn danger", onclick: () => {
          if (!confirm("Kembalikan pad ke isi config.js? Pad hasil edit di browser ini akan hilang.")) return;
          try { localStorage.removeItem(STORAGE_KEY); } catch (_) {}
          pads = fromList(cfg.pads);
          commitPads();
          closeModal();
          toast("Pad dikembalikan ke config.js");
        } }, "Reset ke config.js"),
        h("span", { class: "grow" }),
        h("button", { type: "button", class: "btn", onclick: () => copyToClipboard(ta.value) }, "Salin"),
        h("button", { type: "button", class: "btn", onclick: () => {
          try {
            importPads(ta.value);
          } catch (err) {
            errEl.textContent = err.message;
          }
        } }, "Impor isi kotak"),
        h("button", { type: "button", class: "btn", onclick: closeModal }, "Tutup")
      )
    ));
  }

  // ---------- License ----------
  // Aplikasi Windows/Mac mengunci pad sampai license aktif. server.py biasa tidak memakai license.
  let license = { required: false, active: true, local: true };
  const licenseEl = $("license-screen");

  function licenseActive() {
    return !license.required || license.active;
  }

  function licenseScreenOpen() {
    return !licenseEl.hidden;
  }

  async function fetchLicense() {
    try {
      const res = await fetch("license", { cache: "no-store" });
      if (res.ok) license = await res.json();
    } catch (_) {}
    renderLicenseBanner();
    return license;
  }

  function renderLicenseBanner() {
    const btn = $("btn-license");
    btn.hidden = licenseActive();
    btn.textContent = license.status === "revoked" ? "🔒 License dicabut" : "🔒 Belum aktif";
    document.body.classList.toggle("locked", !licenseActive());
  }

  function closeLicenseScreen() {
    licenseEl.hidden = true;
    licenseEl.replaceChildren();
  }

  function openLicenseScreen() {
    if (overlay) return;
    const msg = h("div", { class: "license-msg", text: license.message || "" });
    let body;

    if (!license.local) {
      // Dibuka dari HP: aktivasi dilakukan di PC/Mac yang menjalankan aplikasi
      body = [
        h("p", { class: "license-sub", text: "Aplikasi Virtual Launchpad di PC/Mac belum diaktifkan. Masukkan license key di PC/Mac itu, lalu tekan Cek lagi." }),
        msg,
        h("div", { class: "license-buttons" },
          h("button", { type: "button", class: "btn", onclick: closeLicenseScreen }, "Nanti"),
          h("button", { type: "button", class: "btn primary", onclick: async () => {
            await fetchLicense();
            if (licenseActive()) {
              closeLicenseScreen();
              toast("License aktif");
            } else {
              msg.textContent = "Belum aktif.";
            }
          } }, "Cek lagi")
        ),
      ];
    } else {
      const input = h("input", { type: "text", class: "license-key", placeholder: "XXXX-XXXX-XXXX-XXXX",
        spellcheck: false, autocomplete: "off", autocapitalize: "characters", maxlength: "40" });
      const buttons = [];
      const setBusy = (busy) => {
        input.disabled = busy;
        buttons.forEach((b) => (b.disabled = busy));
        if (busy) msg.textContent = "Memeriksa license…";
      };
      const activate = async () => {
        if (!input.value.trim()) {
          msg.textContent = "Masukkan license key terlebih dahulu.";
          return;
        }
        setBusy(true);
        try {
          const res = await fetch("license", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ key: input.value }),
          });
          const data = await res.json();
          if (res.ok) license = data;
          msg.textContent = data.message || data.reason || "";
        } catch (err) {
          msg.textContent = "Aplikasi tidak menjawab. Tutup lalu buka lagi Virtual Launchpad.";
        }
        setBusy(false);
        renderLicenseBanner();
        if (licenseActive()) {
          closeLicenseScreen();
          toast("License aktif. Terima kasih!");
          loadPadsFromServer();
        }
      };
      const paste = async () => {
        let text = "";
        try {
          const res = await fetch("license/paste", { method: "POST" });
          if (res.ok) text = (await res.json()).text || "";
        } catch (_) {}
        if (!text && navigator.clipboard) {
          try {
            text = await navigator.clipboard.readText();
          } catch (_) {}
        }
        if (text) input.value = text.trim();
        else msg.textContent = "Clipboard kosong.";
        input.focus();
      };
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") activate();
      });
      buttons.push(
        h("button", { type: "button", class: "btn", onclick: paste }, "Tempel"),
        h("button", { type: "button", class: "btn primary", onclick: activate }, "Aktifkan"),
        h("button", { type: "button", class: "btn", onclick: closeLicenseScreen }, "Nanti")
      );
      body = [
        h("p", { class: "license-sub", text: "Masukkan license key yang kamu terima setelah pembelian. 1 key untuk 1 komputer. Cukup sekali, setelah itu bisa dipakai offline." }),
        input,
        h("div", { class: "license-buttons" }, buttons),
        msg,
      ];
      setTimeout(() => input.focus(), 0);
    }

    licenseEl.replaceChildren(h("div", { class: "license-card" },
      h("div", { class: "license-icon", text: "▦" }),
      h("h2", { text: "Aktifkan Virtual Launchpad" }),
      ...body,
      h("p", { class: "license-foot", text: "Selama belum aktif, pad terkunci. Tampilan tetap bisa dilihat." })
    ));
    licenseEl.hidden = false;
  }

  $("btn-license").addEventListener("click", openLicenseScreen);

  // ---------- Start ----------
  fetchLicense().then(() => {
    if (!licenseActive()) openLicenseScreen();
  });
  buildKeyMap();
  renderGrid();
  render();
  loadPadsFromServer();
  obs.connect();
})();

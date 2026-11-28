// Client minimal untuk OBS WebSocket v5 (bawaan OBS 28+).
// Mendukung autentikasi SHA-256, request/response, dan event.
(function () {
  const RPC_VERSION = 1;
  // Bitmask event yang di-subscribe: Scenes (1<<2) | Inputs (1<<3) | Outputs (1<<6)
  const EVENT_SUBSCRIPTIONS = (1 << 2) | (1 << 3) | (1 << 6);
  const CLOSE_AUTH_FAILED = 4009;

  // SHA-256 murni JS. Dipakai saat crypto.subtle tidak ada, yaitu saat halaman
  // dibuka lewat http://IP-LAN (mis. dari Android) yang bukan secure context.
  const SHA256_K = [
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
  ];
  const rotr = (x, n) => (x >>> n) | (x << (32 - n));

  function sha256Js(bytes) {
    const padLen = ((bytes.length + 9 + 63) >> 6) << 6;
    const msg = new Uint8Array(padLen);
    msg.set(bytes);
    msg[bytes.length] = 0x80;
    const view = new DataView(msg.buffer);
    const bitLen = bytes.length * 8;
    view.setUint32(padLen - 8, Math.floor(bitLen / 0x100000000));
    view.setUint32(padLen - 4, bitLen >>> 0);

    const H = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    const W = new Uint32Array(64);
    for (let off = 0; off < padLen; off += 64) {
      for (let t = 0; t < 16; t++) W[t] = view.getUint32(off + t * 4);
      for (let t = 16; t < 64; t++) {
        const x = W[t - 15];
        const y = W[t - 2];
        const s0 = rotr(x, 7) ^ rotr(x, 18) ^ (x >>> 3);
        const s1 = rotr(y, 17) ^ rotr(y, 19) ^ (y >>> 10);
        W[t] = (W[t - 16] + s0 + W[t - 7] + s1) | 0;
      }

      let [a, b, c, d, e, f, g, h] = H;
      for (let t = 0; t < 64; t++) {
        const S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
        const ch = (e & f) ^ (~e & g);
        const t1 = (h + S1 + ch + SHA256_K[t] + W[t]) | 0;
        const S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
        const maj = (a & b) ^ (a & c) ^ (b & c);
        const t2 = (S0 + maj) | 0;
        h = g; g = f; f = e; e = (d + t1) | 0;
        d = c; c = b; b = a; a = (t1 + t2) | 0;
      }
      [a, b, c, d, e, f, g, h].forEach((v, i) => (H[i] = (H[i] + v) | 0));
    }

    const out = new Uint8Array(32);
    const outView = new DataView(out.buffer);
    H.forEach((v, i) => outView.setUint32(i * 4, v >>> 0));
    return out;
  }

  async function sha256Base64(text) {
    const bytes = new TextEncoder().encode(text);
    const digest = window.crypto && crypto.subtle
      ? new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))
      : sha256Js(bytes);
    return btoa(String.fromCharCode(...digest));
  }

  class ObsClient {
    constructor({ url, password = "", onStatus, onEvent }) {
      this.url = url;
      this.password = password;
      this.onStatus = onStatus || (() => {});
      this.onEvent = onEvent || (() => {});
      this.ws = null;
      this.ready = false;
      this.pending = new Map();
      this.seq = 0;
      this.retryTimer = null;
    }

    connect() {
      clearTimeout(this.retryTimer);

      this.onStatus("connecting");
      let ws;
      try {
        ws = new WebSocket(this.url);
      } catch (err) {
        this.onStatus("error", err.message);
        this.scheduleRetry();
        return;
      }

      this.ws = ws;
      ws.onmessage = (ev) => {
        this.handle(JSON.parse(ev.data)).catch((err) => console.error("OBS:", err));
      };
      ws.onclose = (ev) => {
        this.ready = false;
        this.rejectAll("Koneksi ke OBS terputus");
        if (ev.code === CLOSE_AUTH_FAILED) {
          this.onStatus("auth");
          return; // password salah, jangan retry terus-menerus
        }
        this.onStatus("disconnected");
        this.scheduleRetry();
      };
    }

    scheduleRetry() {
      clearTimeout(this.retryTimer);
      this.retryTimer = setTimeout(() => this.connect(), 3000);
    }

    send(op, d) {
      this.ws.send(JSON.stringify({ op, d }));
    }

    async handle({ op, d }) {
      switch (op) {
        case 0: { // Hello
          const identify = { rpcVersion: RPC_VERSION, eventSubscriptions: EVENT_SUBSCRIPTIONS };
          if (d.authentication) {
            const { challenge, salt } = d.authentication;
            const secret = await sha256Base64(this.password + salt);
            identify.authentication = await sha256Base64(secret + challenge);
          }
          this.send(1, identify);
          break;
        }
        case 2: // Identified
          this.ready = true;
          this.onStatus("connected");
          this.onEvent("Ready", null);
          break;
        case 5: // Event
          this.onEvent(d.eventType, d.eventData);
          break;
        case 7: { // RequestResponse
          const p = this.pending.get(d.requestId);
          if (!p) return;
          this.pending.delete(d.requestId);
          if (d.requestStatus.result) {
            p.resolve(d.responseData || {});
          } else {
            p.reject(new Error(d.requestStatus.comment || `OBS error ${d.requestStatus.code}`));
          }
          break;
        }
      }
    }

    request(requestType, requestData = {}) {
      if (!this.ready) return Promise.reject(new Error("OBS belum terhubung"));
      const requestId = String(++this.seq);
      return new Promise((resolve, reject) => {
        this.pending.set(requestId, { resolve, reject });
        this.send(6, { requestType, requestId, requestData });
      });
    }

    rejectAll(reason) {
      for (const p of this.pending.values()) p.reject(new Error(reason));
      this.pending.clear();
    }
  }

  window.ObsClient = ObsClient;
})();

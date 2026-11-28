# Membuat 8 suara placeholder (sinyal sintetis, bukan rekaman orang lain) untuk tes rantai audio.
# Jalankan: python3 sounds/make_placeholders.py
import math, os, random, struct, wave

HERE = os.path.dirname(os.path.abspath(__file__))
RATE = 44100

def write(name, samples):
    path = os.path.join(HERE, name)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, s)) * 32767)) for s in samples))
    print("dibuat:", name)

def tone(freq, dur, fn=lambda t: 1.0, vib=0.0):
    n = int(RATE * dur)
    out = []
    for i in range(n):
        t = i / RATE
        f = freq + vib * math.sin(2 * math.pi * 6 * t)
        env = fn(t)
        out.append(0.4 * env * math.sin(2 * math.pi * f * t))
    return out

def sweep(f0, f1, dur, fn=lambda t: 1.0):
    n = int(RATE * dur)
    out, phase = [], 0.0
    for i in range(n):
        t = i / RATE
        f = f0 + (f1 - f0) * (t / dur)
        phase += 2 * math.pi * f / RATE
        out.append(0.4 * fn(t) * math.sin(phase))
    return out

def noise(dur, fn):
    random.seed(1)
    return [0.5 * fn(i / RATE) * random.uniform(-1, 1) for i in range(int(RATE * dur))]

decay = lambda k: (lambda t: math.exp(-k * t))

write("01-airhorn.wav", [a + b for a, b in zip(tone(440, 1.2, lambda t: 1 if t < 1.0 else 0), tone(554, 1.2, lambda t: 1 if t < 1.0 else 0))])
write("02-tepuk-tangan.wav", noise(1.6, lambda t: min(1, t * 8) * math.exp(-1.6 * t)))
write("03-tawa.wav", tone(180, 1.0, lambda t: abs(math.sin(2 * math.pi * 6 * t)) * math.exp(-1.5 * t), vib=40))
write("04-drum-roll.wav", noise(1.2, lambda t: 1 if int(t * 24) % 2 == 0 else 0.2))
write("05-wow.wav", sweep(300, 900, 0.9, lambda t: math.exp(-2 * t)))
write("06-boing.wav", sweep(900, 150, 0.7, lambda t: math.exp(-4 * t)))
write("07-ding.wav", tone(1320, 1.0, decay(4)))
write("08-sad-trombone.wav", sweep(330, 200, 1.4, lambda t: 1 if t < 1.1 else 0.3))

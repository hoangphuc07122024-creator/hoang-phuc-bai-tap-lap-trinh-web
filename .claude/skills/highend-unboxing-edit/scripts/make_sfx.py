#!/usr/bin/env python3
"""Synthesise the soft UI sounds used when text / stickers pop in (no third-party samples needed).
  pop.wav     - short bubbly pop for stickers
  ding.wav    - soft two-tone chime for title cards and product labels
  whoosh.wav  - airy swipe, alternative for title cards
Usage: python3 make_sfx.py [out_dir]"""
import os, sys, wave
import numpy as np

SR = 48000

def save(path, x):
    x = x / (np.abs(x).max() + 1e-9) * 0.8
    st = np.repeat((x * 32767).astype(np.int16)[:, None], 2, axis=1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(st.tobytes())

def pop():
    t = np.arange(int(0.14 * SR)) / SR
    f = 420 + 900 * np.exp(-t / 0.018)          # quick upward-then-settling pitch = "bloop"
    ph = 2 * np.pi * np.cumsum(f) / SR
    env = (1 - np.exp(-t / 0.002)) * np.exp(-t / 0.035)
    return np.sin(ph) * env

def ding():
    t = np.arange(int(0.9 * SR)) / SR
    env = (1 - np.exp(-t / 0.003)) * np.exp(-t / 0.22)
    x = (np.sin(2 * np.pi * 1318.5 * t) + 0.55 * np.sin(2 * np.pi * 1975.5 * t)
         + 0.2 * np.sin(2 * np.pi * 2637 * t)) * env
    return x

def whoosh():
    n = int(0.45 * SR); t = np.arange(n) / SR
    noise = np.random.default_rng(1).standard_normal(n)
    # sweep a simple one-pole low-pass cutoff up then down
    cut = 0.02 + 0.25 * np.sin(np.pi * t / t[-1]) ** 2
    y = np.zeros(n); acc = 0.0
    for i in range(n):
        acc += cut[i] * (noise[i] - acc); y[i] = acc
    return y * np.sin(np.pi * t / t[-1]) ** 1.5

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "sfx")
    os.makedirs(out, exist_ok=True)
    for name, fn in [("pop", pop), ("ding", ding), ("whoosh", whoosh)]:
        save(os.path.join(out, name + ".wav"), fn()); print("wrote", name)


# ---- money / payment sounds (intro "lương về") ----
def _bell(f, dur, decay, partials=((1, 1), (2.76, .45), (5.4, .25), (8.9, .12))):
    t = np.arange(int(dur * SR)) / SR
    x = sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t / (decay / (1 + r * 0.35))) for r, a in partials)
    return x * (1 - np.exp(-t / 0.002))

def _place(total, parts):
    out = np.zeros(int(total * SR))
    for start, x, g in parts:
        i = int(start * SR); n = min(len(x), len(out) - i); out[i:i + n] += x[:n] * g
    return out

def ting_ting():          # bank-app style double "ting"
    a = _bell(1760, 0.9, 0.35); b = _bell(2349, 0.9, 0.45)
    return _place(1.25, [(0, a, 1.0), (0.17, b, 1.0)])

def coins():              # scatter of small metallic pings
    rng = np.random.default_rng(7); parts = []
    for k in range(14):
        f = rng.uniform(3500, 6500); parts.append((rng.uniform(0, 0.55), _bell(f, 0.25, 0.05, ((1, 1), (1.5, .5))), rng.uniform(.3, .8)))
    return _place(0.9, parts)

def kaching():            # cash-register: drawer clunk + bright bell + coins
    t = np.arange(int(0.12 * SR)) / SR
    clunk = np.random.default_rng(2).standard_normal(len(t)) * np.exp(-t / 0.02)
    clunk = np.convolve(clunk, np.ones(25) / 25, "same")
    return _place(1.2, [(0, clunk, 1.2), (0.06, _bell(2637, 1.0, 0.5), 1.0), (0.06, _bell(3951, 0.8, 0.35), 0.5), (0.1, coins(), 0.5)])

def pay_beep():           # POS card reader: two short beeps then rising success chime
    t = np.arange(int(0.09 * SR)) / SR
    beep = np.sin(2 * np.pi * 2700 * t) * np.minimum(1, np.minimum(t, t[-1] - t) / 0.004)
    chime = [(0.32 + i * 0.09, _bell(f, 0.6, 0.25, ((1, 1), (2, .3))), 0.8) for i, f in enumerate((1047, 1319, 1568, 2093))]
    return _place(1.2, [(0, beep, 0.7), (0.14, beep, 0.7)] + chime)

def whoosh_fast():
    n = int(0.3 * SR); t = np.arange(n) / SR
    noise = np.random.default_rng(5).standard_normal(n); y = np.zeros(n); acc = 0.0
    cut = 0.03 + 0.5 * np.sin(np.pi * t / t[-1]) ** 2
    for i in range(n):
        acc += cut[i] * (noise[i] - acc); y[i] = acc
    return y * np.sin(np.pi * t / t[-1])

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "sfx")
    for name, fn in [("ting_ting", ting_ting), ("coins", coins), ("kaching", kaching), ("pay_beep", pay_beep), ("whoosh_fast", whoosh_fast)]:
        save(os.path.join(out, name + ".wav"), fn()); print("wrote", name)


# ---- game show sounds ("đoán đúng / đoán sai") ----
def correct():            # bright rising "ting-ting-ting-TING" + sparkle tail
    notes = [(0.00, 1047), (0.09, 1319), (0.18, 1568), (0.27, 2093)]
    parts = [(t0, _bell(f, 0.9 if k == 3 else 0.35, 0.35 if k == 3 else 0.12, ((1, 1), (2, .35), (3, .12))), 0.9)
             for k, (t0, f) in enumerate(notes)]
    rng = np.random.default_rng(9)
    parts += [(0.3 + rng.uniform(0, 0.5), _bell(rng.uniform(3000, 6000), 0.2, 0.04, ((1, 1),)), 0.25) for _ in range(10)]
    return _place(1.3, parts)

def correct_bell():       # quiz-show "da-DING!": quick pickup note into a big bright bell chord + sparkle
    chord = [1047, 1319, 1568, 2093]
    parts = [(0.0, _bell(784, 0.18, 0.05, ((1, 1), (2, .4))), 0.7)]
    parts += [(0.11, _bell(f, 1.4, 0.55, ((1, 1), (2.0, .3), (3.0, .12), (4.2, .06))), 0.75 - 0.1 * k)
              for k, f in enumerate(chord)]
    rng = np.random.default_rng(4)
    parts += [(0.15 + rng.uniform(0, 0.7), _bell(rng.uniform(4000, 7500), 0.15, 0.03, ((1, 1),)), 0.18) for _ in range(14)]
    return _place(1.6, parts)

def boing():              # cartoon spring "boi-oi-oing" for funny face zooms
    t = np.arange(int(0.7 * SR)) / SR
    f = 260 + 140 * np.exp(-t / 0.25) * np.sin(2 * np.pi * 9 * t) + 120 * np.exp(-t / 0.08)
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) + 0.3 * np.sin(2 * ph)
    return x * (1 - np.exp(-t / 0.004)) * np.exp(-t / 0.28)

def dun_dun():            # dramatic "dun dun DUN" suspense hits (verdict moments)
    def hit(f, d):
        t = np.arange(int(d * SR)) / SR
        x = sum(a * np.sin(2 * np.pi * f * h * t) for h, a in ((1, 1), (2, .5), (3, .3), (4, .15)))
        x += 0.6 * np.sin(2 * np.pi * f / 2 * t)
        return np.tanh(1.8 * x) * (1 - np.exp(-t / 0.005)) * np.exp(-t / (d / 2.5))
    return _place(1.6, [(0, hit(147, 0.3), 0.7), (0.32, hit(139, 0.3), 0.7), (0.66, hit(131, 0.9), 0.9)])

def wrong():              # classic quiz buzzer: two harsh low blasts
    def blast(d):
        t = np.arange(int(d * SR)) / SR
        x = np.sign(np.sin(2 * np.pi * 155 * t)) * 0.6 + np.sign(np.sin(2 * np.pi * 157.5 * t)) * 0.4
        x = np.convolve(x, np.ones(6) / 6, "same")
        return x * np.minimum(1, np.minimum(t, d - t) / 0.01)
    return _place(0.75, [(0, blast(0.28), 0.8), (0.36, blast(0.36), 0.8)])

def sad_trombone():       # "wah wah wah waaah"
    out = []
    t0 = 0.0; parts = []
    for k, (f, d) in enumerate([(392, 0.38), (370, 0.38), (349, 0.38), (330, 1.1)]):
        t = np.arange(int(d * SR)) / SR
        fm = f * (1 + (0.012 * np.sin(2 * np.pi * 6 * t) if k == 3 else 0))
        ph = 2 * np.pi * np.cumsum(fm) / SR
        x = sum(a * np.sin(h * ph) for h, a in ((1, 1), (2, .6), (3, .4), (4, .25), (5, .15)))
        env = np.minimum(1, t / 0.04) * np.minimum(1, (d - t) / 0.08) * (1 - 0.3 * np.exp(-t / 0.05))
        parts.append((t0, x * env, 0.5)); t0 += d + 0.03
    return _place(t0 + 0.1, parts)

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "sfx")
    for name, fn in [("correct", correct), ("correct_bell", correct_bell), ("boing", boing), ("dun_dun", dun_dun), ("wrong", wrong), ("sad_trombone", sad_trombone)]:
        save(os.path.join(out, name + ".wav"), fn()); print("wrote", name)

def vine_boom():          # meme "BOOM": deep sub-bass drop + distorted thump, for crash-zoom / repeated-line hits
    t = np.arange(int(1.4 * SR)) / SR
    f = 55 + 70 * np.exp(-t / 0.06)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.35 * np.sin(4 * np.pi * np.cumsum(f) / SR)
    x = np.tanh(3.0 * x) * (1 - np.exp(-t / 0.002)) * np.exp(-t / 0.35)
    n = np.random.default_rng(3).standard_normal(len(t)) * np.exp(-t / 0.015) * 0.4
    return 0.9 * (x + n) / np.max(np.abs(x + n))

def record_scratch():     # DJ record scratch "wiki-wiik" (awkward / wait-what moments)
    t = np.arange(int(0.55 * SR)) / SR
    sp = np.where(t < 0.22, np.sin(np.pi * t / 0.22), -np.sin(np.pi * (t - 0.22) / 0.33))
    ph = np.cumsum(900 * sp) / SR
    rng = np.random.default_rng(5); n = rng.standard_normal(len(t))
    x = np.sin(2 * np.pi * ph * 3) * 0.5 + n * np.abs(sp) * 0.6
    from numpy.fft import rfft, irfft
    X = rfft(x); fr = np.fft.rfftfreq(len(x), 1 / SR); X[(fr < 300) | (fr > 5000)] = 0; x = irfft(X, len(x))
    return 0.85 * x * np.abs(sp) ** 0.5 / np.max(np.abs(x))

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "sfx")
    for name, fn in [("vine_boom", vine_boom), ("record_scratch", record_scratch)]:
        save(os.path.join(out, name + ".wav"), fn()); print("wrote", name)

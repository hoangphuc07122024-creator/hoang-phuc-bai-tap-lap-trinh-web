#!/usr/bin/env python3
"""Tạo nhạc nền phong cách Nhật (koto, taiko, shakuhachi, chuông) – tự tổng hợp, không bản quyền.

Bám đúng lưới beat của nhạc gốc (beats.json) để các điểm cắt hình vẫn khớp:
  intro koto -> lắng (chèn giọng nói) -> trống dồn -> drop 1 (taiko + koto)
  -> break 3 tiếng gõ -> drop 2 (thêm shakuhachi) -> tiếng trống + chuông kết.

python3 japanese_music.py --beats beats.json --out nhac_nhat.wav
"""
import argparse, json
import numpy as np
from scipy.signal import lfilter, fftconvolve, butter, sosfilt
import soundfile as sf

SR = 44100
RNG = np.random.default_rng(7)

def midi(m):
    return 440.0 * 2 ** ((m - 69) / 12)

# Thang âm In (Miyako-bushi) trên D: D Eb G A Bb
SCALE = [50, 51, 55, 57, 58, 62, 63, 67, 69, 70, 74, 75, 79]

def env_exp(n, tau):
    return np.exp(-np.arange(n) / (tau * SR))

def koto(freq, dur=2.5, bright=0.6):
    """Karplus–Strong: tiếng gảy dây giống đàn koto."""
    n = int(dur * SR)
    N = max(2, int(SR / freq))
    burst = RNG.uniform(-1, 1, N)
    burst = lfilter([bright, 1 - bright], [1], burst)  # tiếng gảy mềm hơn
    x = np.zeros(n); x[:N] = burst
    g = 0.996
    a = np.zeros(N + 2); a[0] = 1; a[N] = -g / 2; a[N + 1] = -g / 2
    y = lfilter([1], a, x)
    y *= env_exp(n, dur / 3)
    return y / (np.abs(y).max() + 1e-9)

def taiko(dur=1.2, f0=110, f1=48, gain=1.0):
    n = int(dur * SR); t = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-t * 18)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * env_exp(n, 0.35)
    sos = butter(2, 900, 'low', fs=SR, output='sos')
    hit = sosfilt(sos, RNG.uniform(-1, 1, n)) * env_exp(n, 0.02) * 2.5
    return (body + hit) * gain

def shime(dur=0.25, gain=0.5):
    n = int(dur * SR); t = np.arange(n) / SR
    f = 260 + 140 * np.exp(-t * 60)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * env_exp(n, 0.05)
    sos = butter(2, [1500, 6000], 'band', fs=SR, output='sos')
    snap = sosfilt(sos, RNG.uniform(-1, 1, n)) * env_exp(n, 0.012) * 3
    return (body + snap) * gain

def hyoshigi(gain=0.8):
    """Tiếng gõ phách gỗ."""
    n = int(0.35 * SR); t = np.arange(n) / SR
    tone = (np.sin(2 * np.pi * 2350 * t) + 0.6 * np.sin(2 * np.pi * 3720 * t)) * env_exp(n, 0.03)
    sos = butter(2, [1800, 7000], 'band', fs=SR, output='sos')
    click = sosfilt(sos, RNG.uniform(-1, 1, n)) * env_exp(n, 0.006) * 4
    return (tone + click) * gain

def bell(freq=220, dur=4.0, gain=0.6):
    n = int(dur * SR); t = np.arange(n) / SR
    out = np.zeros(n)
    for ratio, amp, tau in [(1, 1, 1.6), (2.76, 0.5, 0.9), (5.4, 0.25, 0.5), (8.93, 0.12, 0.3)]:
        out += amp * np.sin(2 * np.pi * freq * ratio * t) * env_exp(n, tau)
    return out * gain / 1.9

def shakuhachi(freq, dur, gain=0.35):
    """Sáo trúc: hơi thở + rung (vibrato) tăng dần + luyến nhẹ lên nốt."""
    n = int(dur * SR); t = np.arange(n) / SR
    vib = 1 + 0.006 * np.sin(2 * np.pi * 5.2 * t) * np.clip(t / 0.6, 0, 1)
    bend = 1 - 0.03 * np.exp(-t * 6)            # luyến từ dưới lên
    ph = 2 * np.pi * np.cumsum(freq * vib * bend) / SR
    tone = np.sin(ph) + 0.18 * np.sin(2 * ph) + 0.06 * np.sin(3 * ph)
    sos = butter(2, [freq * 0.8, freq * 3.5], 'band', fs=SR, output='sos')
    breath = sosfilt(sos, RNG.normal(0, 1, n)) * 0.25
    a = np.clip(t / 0.25, 0, 1) * np.clip((dur - t) / 0.4, 0, 1)
    return (tone + breath) * a * gain

def sub(freq, dur, gain=0.5):
    n = int(dur * SR); t = np.arange(n) / SR
    a = np.clip(t / 0.01, 0, 1) * env_exp(n, dur / 2.5)
    return np.sin(2 * np.pi * freq * t) * a * gain

def riser(dur, gain=0.25):
    n = int(dur * SR); t = np.arange(n) / SR
    sos = butter(2, [800, 6000], 'band', fs=SR, output='sos')
    return sosfilt(sos, RNG.normal(0, 1, n)) * (t / dur) ** 2 * gain

def reverb(x, secs=2.8, mix=0.28):
    n = int(secs * SR)
    ir = RNG.normal(0, 1, n) * env_exp(n, secs / 6)
    sos = butter(1, 5000, 'low', fs=SR, output='sos')
    ir = sosfilt(sos, ir); ir /= np.sqrt((ir ** 2).sum())
    wet = np.stack([fftconvolve(x[:, c], ir)[:len(x)] for c in range(2)], axis=1)
    return x * (1 - mix) + wet * mix * 2.2

class Mix:
    def __init__(self, secs):
        self.buf = np.zeros((int(secs * SR), 2))
    def add(self, sig, t, gain=1.0, pan=0.0):
        i = int(t * SR)
        if i >= len(self.buf):
            return
        sig = sig[:len(self.buf) - i] * gain
        l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
        self.buf[i:i + len(sig), 0] += sig * l * 1.414
        self.buf[i:i + len(sig), 1] += sig * r * 1.414

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--beats', required=True)
    ap.add_argument('--out', default='nhac_nhat.wav')
    a = ap.parse_args()
    b = list(json.load(open(a.beats)))
    step = np.mean(np.diff(b[-20:]))
    while len(b) < 110:
        b.append(b[-1] + step)
    END = b[88] + 2.6
    m = Mix(END + 0.1)
    half = lambda i: (b[i] + b[i + 1]) / 2

    # Intro (b0–b12): koto rải nốt mỗi beat + chuông nhẹ
    intro = [62, 67, 69, 70, 69, 67, 63, 62, 67, 70, 74, 69]
    for i, nn in enumerate(intro):
        m.add(koto(midi(nn), 2.5), b[i], 0.42, pan=-0.3 + 0.6 * (i % 2))
    m.add(bell(midi(74), 4, 0.25), b[0], pan=0.2)
    m.add(shakuhachi(midi(69), 3.2), b[4], 0.45, pan=0.1)
    m.add(shakuhachi(midi(67), 2.5), b[9], 0.4, pan=0.1)
    # Lắng (b12–b24): koto thưa, nhỏ dần
    for k, i in enumerate(range(12, 24, 2)):
        m.add(koto(midi([62, 58, 57, 55, 57, 50][k]), 3.0, 0.4), b[i], 0.4 * (1 - k / 8), pan=-0.2)
    m.add(shakuhachi(midi(62), 4.0, 0.3), b[14], 0.6)
    # Dồn vào drop (b24–b26): shime dồn + riser
    for j in range(8):
        t = b[24] + j * (b[26] - b[24]) / 8
        m.add(shime(0.25, 0.25 + 0.05 * j), t, pan=0.2)
    m.add(riser(b[26] - b[24]), b[24])

    def groove(i0, i1, full=False):
        bass = [50, 50, 55, 53] if not full else [50, 55, 57, 53]
        motif = [62, 69, 67, 70, 69, 67, 63, 67]
        for i in range(i0, i1):
            bar_pos = (i - i0) % 4
            if bar_pos in (0, 2):
                m.add(taiko(1.2, gain=0.9), b[i])
            else:
                m.add(taiko(0.6, 160, 90, 0.45), b[i], pan=0.15)
            m.add(shime(0.2, 0.32), half(i), pan=-0.25)
            if bar_pos == 0:
                m.add(sub(midi(bass[((i - i0) // 4) % 4] - 12), 4 * step, 0.55), b[i])
            # koto móc nốt (8th)
            m.add(koto(midi(motif[(2 * (i - i0)) % 8]), 0.9, 0.7), b[i], 0.28, pan=-0.35)
            m.add(koto(midi(motif[(2 * (i - i0) + 1) % 8]), 0.9, 0.7), half(i), 0.24, pan=0.35)
        if full:   # drop 2: thêm giai điệu sáo
            phrase = [(74, 2), (75, 1), (74, 1), (70, 2), (69, 2)]
            t = i0
            for nn, ln in phrase:
                m.add(shakuhachi(midi(nn), ln * step + 0.1, 0.32), b[t], 1.0, pan=0.05)
                t += ln

    groove(26, 66)
    # Break (b66–b70): giữ 1 nốt, 3 tiếng gõ đúng b67, b68, b69
    m.add(koto(midi(62), 2.0), b[66], 0.4)
    for i in (67, 68, 69):
        m.add(taiko(1.0, 130, 60, 1.0), b[i]); m.add(hyoshigi(0.7), b[i], pan=0.1)
    groove(70, 86, full=True)
    m.add(bell(midi(62), 3, 0.3), b[70], pan=-0.2)
    m.add(koto(midi(74), 2.0), b[86], 0.35)
    # Kết: im lặng b87–b88, rồi trống lớn + chuông ngân
    m.add(taiko(2.5, 100, 40, 1.4), b[88])
    m.add(hyoshigi(0.9), b[88])
    m.add(bell(midi(50), 3.0, 0.7), b[88])
    m.add(bell(midi(62), 3.0, 0.35), b[88])

    out = reverb(m.buf)
    out = np.tanh(out / (np.abs(out).max() + 1e-9) * 1.6) * 0.4  # nén nhẹ, âm lượng cân với giọng nói
    fade = int(0.4 * SR); out[-fade:] *= np.linspace(1, 0, fade)[:, None]
    sf.write(a.out, out.astype(np.float32), SR)
    print('Xong:', a.out, f'{len(out)/SR:.1f}s')

if __name__ == '__main__':
    main()

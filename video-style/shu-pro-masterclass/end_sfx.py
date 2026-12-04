#!/usr/bin/env python3
"""Thay tiếng "boom" ở màn kết bằng hiệu ứng kiểu Nhật:
koto lướt dây dồn lên -> taiko + phách gỗ (hyoshigi) + chuông chùa ngân dài.

python3 end_sfx.py --video final.mp4 --beats beats.json --out final_ket_nhat.mp4
"""
import argparse, json, os, subprocess, tempfile
import numpy as np
import soundfile as sf
from japanese_music import SR, Mix, koto, taiko, hyoshigi, bell, midi, reverb

VOICE_AT_BEAT, INSERT_FRAMES, FPS = 24, 178, 30   # khớp build.py

def make_sfx(lead, length):
    m = Mix(length)
    # koto lướt dây theo thang In, dồn vào cú kết
    notes = [50, 51, 55, 57, 58, 62, 63, 67, 69, 70]
    for i, nn in enumerate(notes):
        t = lead * (i / len(notes)) ** 0.7
        m.add(koto(midi(nn), 2.0, 0.7), t, 0.22 + 0.02 * i, pan=-0.5 + i / len(notes))
    hit = lead
    m.add(taiko(2.5, 100, 40, 1.3), hit)
    m.add(hyoshigi(0.9), hit, pan=-0.1)
    m.add(hyoshigi(0.6), hit + 0.14, pan=0.1)          # "ka-chin" hai tiếng phách
    m.add(bell(midi(50), length - hit, 0.75), hit)     # chuông chùa trầm
    m.add(bell(midi(62), length - hit, 0.3), hit, pan=0.2)
    out = reverb(m.buf, secs=3.5, mix=0.35)
    out = np.tanh(out / (np.abs(out).max() + 1e-9) * 1.3) * 0.55
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', required=True); ap.add_argument('--beats', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--lead', type=float, default=0.42, help='koto bắt đầu trước cú kết bao nhiêu giây')
    a = ap.parse_args()
    b = json.load(open(a.beats))
    hit = b[88] + INSERT_FRAMES / FPS                 # thời điểm cú kết trên video
    dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0',
                                a.video], capture_output=True, text=True).stdout)
    start = hit - a.lead
    wav = os.path.join(tempfile.mkdtemp(prefix='sfx_'), 'sfx.wav')
    sf.write(wav, make_sfx(a.lead, dur - start + 0.2).astype(np.float32), SR)
    d = int(round(start * 1000))
    fc = (f"[0:a]atrim=0:{hit:.3f},afade=t=out:st={hit - 0.06:.3f}:d=0.06,aformat=sample_rates={SR}:channel_layouts=stereo[m];"
          f"[1:a]adelay={d}|{d},aformat=sample_rates={SR}:channel_layouts=stereo[s];"
          f"[m][s]amix=inputs=2:normalize=0:duration=longest,atrim=0:{dur:.3f},"
          f"afade=t=out:st={dur - 0.6:.3f}:d=0.6[a]")
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', a.video, '-i', wav, '-filter_complex', fc,
                    '-map', '0:v', '-map', '[a]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
                    '-movflags', '+faststart', a.out], check=True)
    print(f'Xong: {a.out} (cú kết tại {hit:.2f}s)')

if __name__ == '__main__':
    main()

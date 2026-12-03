#!/usr/bin/env python3
"""Dựng video dọc 9:16 theo phong cách video mẫu (event recap, cắt theo beat ~129 BPM).

Cách dùng:
  python3 beat_edit.py --music nhac.mp3 --clips thu_muc_clip/ --out ket_qua.mp4
  (tuỳ chọn) --bpm 129 --offset 0.07 --duration 42 --seed 1

Cấu trúc dựng (lấy từ video mẫu 44.8s):
  0  - 6s   : cắt mỗi 1 beat (~0.47s), đen trắng      -> intro dồn dập
  6  - 13s  : cắt mỗi 2 beat, đen trắng               -> nhạc lắng, show sản phẩm
  13 - 32s  : cắt mỗi 2 beat, màu nhạt (desaturate)   -> drop, toàn cảnh sự kiện
  32 - 38s  : cắt mỗi 2 beat, màu đầy đủ, punch-in    -> cao trào
  38 - hết  : cắt mỗi 1 beat rồi fade out             -> kết
"""
import argparse, os, random, subprocess, tempfile, json

W, H, FPS = 1080, 1920, 30
VIDEO_EXT = ('.mp4', '.mov', '.m4v', '.mkv', '.avi')

# (bắt đầu giây, beat mỗi cắt, độ bão hoà màu 0..1, zoom punch-in)
SECTIONS = [
    (0, 1, 0.0, 1.00),
    (6, 2, 0.0, 1.04),
    (13, 2, 0.35, 1.06),
    (32, 2, 1.0, 1.10),
    (38, 1, 0.6, 1.06),
]

def probe_dur(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                          '-of', 'json', path], capture_output=True, text=True).stdout
    return float(json.loads(out)['format']['duration'])

def section_at(t):
    cur = SECTIONS[0]
    for s in SECTIONS:
        if t >= s[0]:
            cur = s
    return cur

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--music', required=True)
    ap.add_argument('--clips', required=True)
    ap.add_argument('--out', default='output.mp4')
    ap.add_argument('--bpm', type=float, default=129.0)
    ap.add_argument('--offset', type=float, default=0.07, help='giây tới beat đầu tiên')
    ap.add_argument('--duration', type=float, default=42.0)
    ap.add_argument('--seed', type=int, default=1)
    a = ap.parse_args()
    random.seed(a.seed)

    clips = sorted(os.path.join(a.clips, f) for f in os.listdir(a.clips)
                   if f.lower().endswith(VIDEO_EXT))
    if not clips:
        raise SystemExit('Không tìm thấy clip nào trong ' + a.clips)
    durs = {c: probe_dur(c) for c in clips}
    beat = 60.0 / a.bpm

    # Lập danh sách các điểm cắt đúng beat
    cuts, t = [0.0], a.offset
    while t < a.duration:
        _, n, _, _ = section_at(t)
        t += n * beat
        cuts.append(min(t, a.duration))
    cuts = sorted(set(round(c, 3) for c in cuts))

    tmp = tempfile.mkdtemp(prefix='beat_edit_')
    parts = []
    for i in range(len(cuts) - 1):
        start, end = cuts[i], cuts[i + 1]
        nframes = round(end * FPS) - round(start * FPS)  # tính theo frame để không lệch beat
        if nframes < 1:
            continue
        seg = nframes / FPS
        _, _, sat, zoom = section_at(start)
        clip = clips[i % len(clips)]
        ss = random.uniform(0, max(0.0, durs[clip] - seg - 0.1))
        z = zoom if i % 2 else 1.0  # punch-in xen kẽ
        vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
              f"scale=iw*{z}:ih*{z},crop={W}:{H},"
              f"eq=saturation={sat}:contrast=1.12,fps={FPS},setsar=1")
        out = os.path.join(tmp, f'p{i:04d}.mp4')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{ss:.3f}', '-i', clip,
                        '-vf', vf, '-frames:v', str(nframes), '-an', '-c:v', 'libx264',
                        '-preset', 'veryfast', '-crf', '18', out], check=True)
        parts.append(out)

    lst = os.path.join(tmp, 'list.txt')
    with open(lst, 'w') as f:
        f.writelines(f"file '{p}'\n" for p in parts)
    fade_st = max(0, a.duration - 1.5)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst,
                    '-i', a.music, '-map', '0:v', '-map', '1:a',
                    '-vf', f'fade=t=out:st={fade_st}:d=1.5',
                    '-af', f'afade=t=out:st={fade_st}:d=1.5',
                    '-t', str(a.duration), '-c:v', 'libx264', '-crf', '18',
                    '-c:a', 'aac', '-b:a', '192k', '-shortest', a.out], check=True)
    print(f'Xong: {a.out} ({len(parts)} cảnh, {a.bpm} BPM)')

if __name__ == '__main__':
    main()

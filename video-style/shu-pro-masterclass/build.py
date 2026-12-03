#!/usr/bin/env python3
"""Recap "shu uemura – SHU PRO MASTER CLASS" theo phong cách video mẫu (màu gốc).

python3 build.py --main video_goc.mov --net video_lam_net.mov --hands IMG_9213.mov \
    --voice IMG_9208.mov --voice-end 7.3 --music nhac.m4a --beats beats.json --out recap.mp4

- Mỗi cảnh chỉ dùng 1 lần (không lặp).
- Đoạn lồng tiếng chèn vào ~giây 12 (chỗ nhạc lắng), sau đó nhạc vào drop.
"""
import argparse, json, os, subprocess, tempfile
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
FONT_DIR = '/usr/share/fonts/opentype/inter/'
LETTERBOX = [(185.9, 208.7), (230.3, 252.8)]  # đoạn quay ngang trong video gốc
VOICE_AT_BEAT = 24                             # chèn giọng nói tại beat 24 (~11.9s)

# (nguồn, giây trong nguồn, số beat, hiệu ứng) – mỗi dòng là một cảnh khác nhau
SHOTS = [
    # Intro – đến sự kiện
    ('main', 0.2, 1, ''),    # bước qua cổng vòm
    ('main', 3.3, 1, ''),    # đi vào sảnh
    ('main', 13.2, 1, ''),   # nhóm khách
    ('main', 7.4, 1, ''),    # tạo dáng phông đỏ
    ('main', 4.6, 2, ''),    # hộp sản phẩm + gương đèn
    ('main', 11.0, 2, ''),   # hai người phông đỏ
    ('main', 15.6, 2, ''),   # khách ngồi cầm face chart
    ('main', 18.4, 2, ''),   # cận tay cầm giấy
    # Nhạc lắng – chi tiết
    ('main', 20.5, 2, ''),   # khán phòng
    ('main', 24.1, 2, ''),   # sân khấu logo shu uemura
    ('main', 31.3, 2, ''),   # màn hình mắt
    ('main', 33.1, 2, ''),   # màn hình 94%
    ('main', 35.0, 2, ''),   # khách nhìn nghiêng
    ('hands', 0.2, 2, ''),   # tay cầm face chart (clip mới)
    # ---- chèn giọng nói ở đây ----
    ('main', 29.2, 2, ''),   # sân khấu tối – dồn vào drop
    # Drop 1
    ('main', 38.4, 2, ''), ('main', 44.0, 2, ''), ('main', 50.4, 2, ''), ('main', 53.2, 4, ''),
    ('main', 188.0, 2, ''), ('main', 194.0, 4, ''), ('main', 56.0, 2, ''), ('main', 92.5, 4, ''),
    ('main', 98.6, 2, ''), ('main', 104.8, 2, ''), ('main', 128.0, 4, ''), ('main', 160.0, 4, ''),
    ('main', 168.6, 2, ''), ('main', 212.0, 4, ''),
    # Break – 1 cảnh giữ + 3 nhịp gõ (SHU / PRO / MASTER CLASS)
    ('main', 176.0, 1, ''), ('main', 151.0, 1, 'flash'), ('main', 185.3, 1, 'flash'), ('net', 0.3, 1, 'flash'),
    # Drop 2 – masterclass
    ('main', 222.4, 2, 'flash'), ('main', 226.0, 2, ''), ('main', 235.0, 2, ''), ('main', 254.0, 2, ''),
    # Kết
    ('main', 205.3, 2, ''), ('net', 2.6, 3, ''), ('main', 69.0, 4, ''),
]

def text_png(path, lines):
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    for txt, font, size, track, dy in lines:
        f = ImageFont.truetype(FONT_DIR + font, size)
        widths = [d.textlength(c, font=f) for c in txt]
        x = (W - sum(widths) - track * (len(txt) - 1)) / 2; y = H / 2 + dy - size / 2
        for c, w in zip(txt, widths):
            d.text((x + 3, y + 3), c, font=f, fill=(0, 0, 0, 110))
            d.text((x, y), c, font=f, fill=(255, 255, 255, 255)); x += w + track
    img.save(path)

def sub_png(path, txt, size=40, y=1520):
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    f = ImageFont.truetype(FONT_DIR + 'Inter-Medium.otf', size)
    l, t, r, b = d.textbbox((0, 0), txt, font=f); x = (W - (r - l)) / 2
    d.rounded_rectangle((x - 28, y - 18, x + (r - l) + 28, y + (b - t) + 26), radius=14, fill=(0, 0, 0, 150))
    d.text((x - l, y - t), txt, font=f, fill=(255, 255, 255, 255)); img.save(path)

FILL = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"

def shot_filter(src, t, fx, idx, nframes):
    if src == 'main' and any(a <= t <= b for a, b in LETTERBOX):
        v = ("crop=1080:608:0:656,split[a][b];"
             f"[a]{FILL},gblur=sigma=30,eq=brightness=-0.15[bg];"
             f"[b]scale=-2:900,crop={W}:900[fg];[bg][fg]overlay=0:(H-h)/2")
    else:
        z = 1.07 if idx % 2 else 1.0  # punch-in xen kẽ
        v = f"{FILL},scale={int(W*z)//2*2}:{int(H*z)//2*2},crop={W}:{H}"
    v += f",fps={FPS},setsar=1,format=yuv420p"
    if fx == 'flash':
        v += f",fade=t=in:st=0:d={min(0.2, nframes / FPS):.3f}:color=white"
    return v

INTRO_SUBS = [(1.15, 3.65, 'Beautiful makeup starts with beautiful skin'),
              (4.0, 7.3, 'Makeup đẹp phải bắt đầu từ một làn da đẹp')]

def run(*args):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *args], check=True)

def main():
    ap = argparse.ArgumentParser()
    for k in ('main', 'net', 'hands', 'voice', 'music', 'beats'):
        ap.add_argument('--' + k, required=True)
    ap.add_argument('--voice-start', type=float, default=3.95)  # chỉ lấy câu "Một makeup đẹp ... làn da đẹp"
    ap.add_argument('--voice-end', type=float, default=7.3)
    ap.add_argument('--subs', action='store_true', help='thêm phụ đề cho đoạn giọng nói')
    ap.add_argument('--out', default='recap.mp4')
    a = ap.parse_args()
    srcs = {'main': a.main, 'net': a.net, 'hands': a.hands}
    beats = json.load(open(a.beats))
    tmp = tempfile.mkdtemp(prefix='shu_')

    used = [(s, t) for s, t, _, _ in SHOTS]
    assert len(used) == len(set(used)), 'Có cảnh bị lặp'

    # 1) Dựng phần nhạc (theo thời gian của nhạc)
    bounds, bi = [0.0], 1
    for _, _, n, _ in SHOTS:
        bounds.append(beats[bi + n - 1]); bi += n
    END_HIT = beats[88]; TOTAL = END_HIT + 2.6
    parts = []
    for i, ((src, t, n, fx), s, e) in enumerate(zip(SHOTS, bounds, bounds[1:])):
        nf = round(e * FPS) - round(s * FPS)
        out = os.path.join(tmp, f'p{i:03d}.mp4')
        run('-ss', str(t), '-i', srcs[src], '-an', '-filter_complex', shot_filter(src, t, fx, i, nf),
            '-frames:v', str(nf), '-c:v', 'libx264', '-preset', 'fast', '-crf', '17', out)
        parts.append(out)
    nf_black = round(TOTAL * FPS) - round(bounds[-1] * FPS)
    black = os.path.join(tmp, 'black.mp4')
    run('-f', 'lavfi', '-i', f'color=black:s={W}x{H}:r={FPS}', '-frames:v', str(nf_black),
        '-pix_fmt', 'yuv420p', '-c:v', 'libx264', black)
    parts.append(black)
    lst = os.path.join(tmp, 'list.txt')
    open(lst, 'w').writelines(f"file '{p}'\n" for p in parts)

    T = {'logo':  [('shu uemura', 'Inter-ExtraLight.otf', 130, 14, 0)],
         'shu':   [('SHU', 'Inter-Bold.otf', 220, 30, 0)],
         'pro':   [('PRO', 'Inter-Bold.otf', 220, 30, 0)],
         'mc':    [('MASTER', 'Inter-Bold.otf', 170, 22, -100), ('CLASS', 'Inter-Bold.otf', 170, 22, 100)],
         'title': [('shu uemura', 'Inter-ExtraLight.otf', 64, 10, 560),
                   ('SHU PRO MASTER CLASS', 'Inter-SemiBold.otf', 58, 12, 650)],
         'end':   [('shu uemura', 'Inter-ExtraLight.otf', 140, 14, -60),
                   ('SHU PRO MASTER CLASS', 'Inter-Medium.otf', 50, 16, 90)]}
    for k, v in T.items():
        text_png(os.path.join(tmp, k + '.png'), v)
    b = beats
    overlays = [('logo', b[1], b[12] - 0.05, 0.4), ('logo', b[26], b[28], 0.0),
                ('shu', b[67], b[68], 0.0), ('pro', b[68], b[69], 0.0), ('mc', b[69], b[70], 0.0),
                ('title', b[70], b[86], 0.3), ('end', END_HIT, TOTAL, 0.25)]
    inputs, fc, last = ['-f', 'concat', '-safe', '0', '-i', lst, '-i', a.music], '', '0:v'
    for j, (k, s, e, fd) in enumerate(overlays):
        inputs += ['-loop', '1', '-t', f'{TOTAL:.3f}', '-i', os.path.join(tmp, k + '.png')]
        src = f'[{j+2}:v]format=rgba'
        if fd:
            src += f',fade=t=in:st={s:.3f}:d={fd}:alpha=1,fade=t=out:st={e-fd:.3f}:d={fd}:alpha=1'
        fc += f"{src}[t{j}];[{last}][t{j}]overlay=enable='between(t,{s:.3f},{e:.3f})'[v{j}];"
        last = f'v{j}'
    body = os.path.join(tmp, 'body.mp4')
    fc += f"[{last}]fade=t=out:st={TOTAL-0.6:.3f}:d=0.6,format=yuv420p[vout];[1:a]apad,atrim=0:{TOTAL:.3f}[aout]"
    run(*inputs, '-filter_complex', fc, '-map', '[vout]', '-map', '[aout]', '-t', f'{TOTAL:.3f}',
        '-r', str(FPS), '-c:v', 'libx264', '-preset', 'medium', '-crf', '16', '-pix_fmt', 'yuv420p',
        '-c:a', 'pcm_s16le', '-f', 'mov', body)

    # 2) Chèn đoạn giọng nói tại beat VOICE_AT_BEAT (cắt đúng frame)
    cut_f = round(beats[VOICE_AT_BEAT] * FPS)
    cut = cut_f / FPS
    vs, ve = a.voice_start, a.voice_end
    dur = ve - vs
    fc = (f"[0:v]trim=end_frame={cut_f},setpts=PTS-STARTPTS[v1];"
          f"[0:v]trim=start_frame={cut_f},setpts=PTS-STARTPTS[v3];"
          f"[0:a]atrim=0:{cut:.4f},asetpts=PTS-STARTPTS,afade=t=out:st={cut-0.6:.4f}:d=0.6[a1];"
          f"[0:a]atrim=start={cut:.4f},asetpts=PTS-STARTPTS,afade=t=in:d=0.3[a3];"
          f"[1:v]{FILL},fps={FPS},setsar=1,trim={vs}:{ve},setpts=PTS-STARTPTS[vv0];")
    inputs, last = ['-i', body, '-i', a.voice], 'vv0'
    for j, (s, e, txt) in enumerate(INTRO_SUBS if a.subs else []):
        s, e = s - vs, e - vs
        png = os.path.join(tmp, f'sub{j}.png'); sub_png(png, txt)
        inputs += ['-loop', '1', '-t', f'{dur:.3f}', '-i', png]
        fc += (f"[{j+2}:v]format=rgba,fade=t=in:st={s}:d=0.2:alpha=1,fade=t=out:st={e-0.2}:d=0.2:alpha=1[s{j}];"
               f"[{last}][s{j}]overlay=enable='between(t,{s},{e})'[vv{j+1}];")
        last = f'vv{j+1}'
    fc += (f"[{last}]format=yuv420p[v2];"
           f"[1:a]atrim={vs}:{ve},asetpts=PTS-STARTPTS,aformat=sample_rates=44100:channel_layouts=stereo,"
           f"afade=t=in:d=0.08,afade=t=out:st={dur-0.25:.3f}:d=0.25[a2];"
           f"[a1]aformat=sample_rates=44100:channel_layouts=stereo[a1f];"
           f"[a3]aformat=sample_rates=44100:channel_layouts=stereo[a3f];"
           f"[v1][a1f][v2][a2][v3][a3f]concat=n=3:v=1:a=1[v][a]")
    run(*inputs, '-filter_complex', fc, '-map', '[v]', '-map', '[a]', '-c:v', 'libx264', '-preset', 'medium',
        '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', a.out)
    print(f'Xong: {a.out} – {len(SHOTS)} cảnh khác nhau, giọng nói chèn tại {cut:.2f}s')

if __name__ == '__main__':
    main()

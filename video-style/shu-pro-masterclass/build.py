#!/usr/bin/env python3
"""Dựng lại recap "shu uemura – SHU PRO MASTER CLASS" theo phong cách video mẫu.

python3 build.py --src video_goc.mov --music nhac.m4a --beats beats.json --out recap.mp4 \
    [--keep-color] [--intro doan_mo.mov --intro-end 7.3]

--keep-color : giữ màu gốc (không đen trắng / giảm màu)
--intro      : đoạn mở giữ nguyên tiếng nói gốc, sau đó mới vào nhạc
"""
import argparse, json, os, subprocess, tempfile
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
FONT_DIR = '/usr/share/fonts/opentype/inter/'
LETTERBOX = [(185.9, 208.7), (230.3, 252.8)]  # đoạn quay ngang nằm trong khung dọc

# (giây trong video gốc, số beat, màu: 0=đen trắng .. 1=đầy đủ, hiệu ứng)
BW, MUTED, FULL, WARM = 0.0, 0.35, 1.0, 0.8
SHOTS = (
    # Intro – cắt mỗi beat, đen trắng (tiêu đề "shu uemura")
    [(t, 1, BW, '') for t in (0.2, 1.6, 3.3, 4.5, 6.0, 7.4, 9.0, 11.0, 13.2, 15.6, 18.4, 17.0)]
    # Nhạc lắng – 2 beat, chi tiết / màn hình
    + [(t, 2, BW, '') for t in (20.5, 24.2, 26.0, 31.3, 33.15, 35.0, 38.4)]
    # Drop 1 – 2 beat, màu nhạt
    + [(t, 2, MUTED, '') for t in (40.0, 44.0, 47.0, 50.4, 53.2, 56.0, 63.0, 69.0, 72.5, 76.0,
                                    84.0, 88.0, 92.5, 98.6, 104.8, 128.0, 151.0, 168.6, 176.0, 195.0)]
    # Break – 1 cảnh giữ + 3 nhịp gõ (flash trắng, chữ SHU / PRO / MASTER CLASS)
    + [(210.0, 1, MUTED, ''), (243.0, 1, BW, 'flash'), (160.0, 1, BW, 'flash'), (115.0, 1, BW, 'flash')]
    # Drop 2 – màu đầy đủ, backdrop masterclass
    + [(t, 2, FULL, 'flash' if i == 0 else '') for i, t in enumerate((222.4, 225.0, 253.5, 227.5))]
    # Đuôi – cắt mỗi beat
    + [(t, 1, WARM, '') for t in (213.0, 217.0, 180.0, 199.0, 141.0, 100.0, 86.5, 256.5, 1.0)]
)

def text_png(path, lines, pad=0):
    """lines: [(text, font file, size, tracking px, y offset)] -> PNG trong suốt 1080x1920."""
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for txt, font, size, track, dy in lines:
        f = ImageFont.truetype(FONT_DIR + font, size)
        widths = [d.textlength(c, font=f) for c in txt]
        total = sum(widths) + track * (len(txt) - 1)
        x, y = (W - total) / 2, H / 2 + dy - size / 2
        for c, w in zip(txt, widths):
            d.text((x + 3, y + 3), c, font=f, fill=(0, 0, 0, 110))  # bóng nhẹ cho dễ đọc
            d.text((x, y), c, font=f, fill=(255, 255, 255, 255))
            x += w + track
    img.save(path)

KEEP_COLOR = False

def shot_filter(t, sat, fx, idx, nframes):
    lb = any(a <= t <= b for a, b in LETTERBOX)
    zoom = 1.07 if idx % 2 else 1.0  # punch-in xen kẽ
    if lb:  # khung ngang: nền mờ + hình chính phóng to giữa
        v = ("crop=1080:608:0:656,split[a][b];"
             f"[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},gblur=sigma=30,eq=brightness=-0.15[bg];"
             f"[b]scale=-2:900,crop={W}:900[fg];[bg][fg]overlay=0:(H-h)/2")
    else:
        v = f"scale={int(W*zoom)//2*2}:{int(H*zoom)//2*2},crop={W}:{H}"
    if not KEEP_COLOR:
        v += f",eq=saturation={sat}:contrast={1.2 if sat < 0.5 else 1.08}"
    v += f",fps={FPS},setsar=1,format=yuv420p"
    if fx == 'flash':
        v += f",fade=t=in:st=0:d={min(0.2, nframes/FPS):.3f}:color=white"
    return v

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True); ap.add_argument('--music', required=True)
    ap.add_argument('--beats', required=True); ap.add_argument('--out', default='recap.mp4')
    ap.add_argument('--keep-color', action='store_true')
    ap.add_argument('--intro'); ap.add_argument('--intro-end', type=float, default=None)
    a = ap.parse_args()
    global KEEP_COLOR
    KEEP_COLOR = a.keep_color
    final_out = a.out
    if a.intro:
        a.out = os.path.join(tempfile.mkdtemp(prefix='shu_'), 'recap_body.mp4')
    beats = json.load(open(a.beats))
    tmp = tempfile.mkdtemp(prefix='shu_')

    # Mốc thời gian từng cảnh (đúng beat, quy ra frame để không trôi)
    bounds, bi = [0.0], 1  # cảnh đầu chạy từ 0 tới beat 1
    for _, n, _, _ in SHOTS:
        bounds.append(beats[bi + n - 1])
        bi += n
    END_HIT = beats[88]        # cú "boom" cuối của nhạc
    TOTAL = END_HIT + 2.6
    parts = []
    for i, ((t, n, sat, fx), s, e) in enumerate(zip(SHOTS, bounds, bounds[1:])):
        nf = round(e * FPS) - round(s * FPS)
        out = os.path.join(tmp, f'p{i:03d}.mp4')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(t), '-i', a.src, '-an',
                        '-filter_complex', shot_filter(t, sat, fx, i, nf), '-frames:v', str(nf),
                        '-c:v', 'libx264', '-preset', 'fast', '-crf', '17', out], check=True)
        parts.append(out)
    # Khoảng lặng đen trước cú boom + end card nền đen
    nf_black = round(TOTAL * FPS) - round(bounds[-1] * FPS)
    black = os.path.join(tmp, 'black.mp4')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'color=black:s={W}x{H}:r={FPS}',
                    '-frames:v', str(nf_black), '-pix_fmt', 'yuv420p', '-c:v', 'libx264', black], check=True)
    parts.append(black)
    lst = os.path.join(tmp, 'list.txt')
    open(lst, 'w').writelines(f"file '{p}'\n" for p in parts)

    # Chữ nhấn
    T = {
        'logo':  [('shu uemura', 'Inter-ExtraLight.otf', 130, 14, 0)],
        'shu':   [('SHU', 'Inter-Bold.otf', 220, 30, 0)],
        'pro':   [('PRO', 'Inter-Bold.otf', 220, 30, 0)],
        'mc':    [('MASTER', 'Inter-Bold.otf', 170, 22, -100), ('CLASS', 'Inter-Bold.otf', 170, 22, 100)],
        'title': [('shu uemura', 'Inter-ExtraLight.otf', 64, 10, 560),
                  ('SHU PRO MASTER CLASS', 'Inter-SemiBold.otf', 58, 12, 650)],
        'end':   [('shu uemura', 'Inter-ExtraLight.otf', 140, 14, -60),
                  ('SHU PRO MASTER CLASS', 'Inter-Medium.otf', 50, 16, 90)],
    }
    for k, v in T.items():
        text_png(os.path.join(tmp, k + '.png'), v)
    b = beats
    # (ảnh, bắt đầu, kết thúc, fade)
    overlays = [('logo', b[1], b[12] - 0.05, 0.4),     # mở đầu
                ('logo', b[26], b[28], 0.0),           # drop 1
                ('shu', b[67], b[68], 0.0), ('pro', b[68], b[69], 0.0), ('mc', b[69], b[70], 0.0),
                ('title', b[70], b[86], 0.3),          # drop 2 – lower title
                ('end', END_HIT, TOTAL, 0.25)]         # end card
    inputs, fc, last = ['-f', 'concat', '-safe', '0', '-i', lst, '-i', a.music], '', '0:v'
    for j, (k, s, e, fd) in enumerate(overlays):
        inputs += ['-loop', '1', '-t', f'{TOTAL:.3f}', '-i', os.path.join(tmp, k + '.png')]
        src = f'[{j+2}:v]format=rgba'
        if fd:
            src += f',fade=t=in:st={s:.3f}:d={fd}:alpha=1,fade=t=out:st={e-fd:.3f}:d={fd}:alpha=1'
        fc += f"{src}[t{j}];[{last}][t{j}]overlay=enable='between(t,{s:.3f},{e:.3f})'[v{j}];"
        last = f'v{j}'
    fc += f"[{last}]fade=t=out:st={TOTAL-0.6:.3f}:d=0.6,format=yuv420p[vout];" \
          f"[1:a]apad,atrim=0:{TOTAL:.3f}[aout]"
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *inputs, '-filter_complex', fc,
                    '-map', '[vout]', '-map', '[aout]', '-t', f'{TOTAL:.3f}', '-r', str(FPS),
                    '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
                    '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', a.out], check=True)
    if a.intro:
        build_with_intro(a.intro, a.intro_end, a.out, final_out)
    print('Xong:', final_out, f'{len(SHOTS)} cảnh')

# Phụ đề cho đoạn mở (theo lời nói trong clip)
INTRO_SUBS = [(1.15, 3.65, 'Beautiful makeup starts with beautiful skin'),
              (4.0, 7.3, 'Makeup đẹp phải bắt đầu từ một làn da đẹp')]

def sub_png(path, txt, size=40, y=1520):
    """Phụ đề có nền tối bo góc, dễ đọc trên cảnh sáng."""
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(FONT_DIR + 'Inter-Medium.otf', size)
    l, t, r, b = d.textbbox((0, 0), txt, font=f)
    x = (W - (r - l)) / 2
    d.rounded_rectangle((x - 28, y - 18, x + (r - l) + 28, y + (b - t) + 26), radius=14, fill=(0, 0, 0, 150))
    d.text((x - l, y - t), txt, font=f, fill=(255, 255, 255, 255))
    img.save(path)

def build_with_intro(intro, intro_end, body, out):
    tmp = tempfile.mkdtemp(prefix='shu_intro_')
    end = intro_end or float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                            '-of', 'csv=p=0', intro], capture_output=True, text=True).stdout)
    inputs, fc = ['-i', intro, '-i', body], (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,"
                                            f"crop={W}:{H},fps={FPS},setsar=1,trim=0:{end},setpts=PTS-STARTPTS[i0];")
    last = 'i0'
    for j, (s, e, txt) in enumerate(INTRO_SUBS):
        png = os.path.join(tmp, f'sub{j}.png')
        sub_png(png, txt)
        inputs += ['-loop', '1', '-t', f'{end:.3f}', '-i', png]
        fc += (f"[{j+2}:v]format=rgba,fade=t=in:st={s}:d=0.2:alpha=1,fade=t=out:st={e-0.2}:d=0.2:alpha=1[s{j}];"
               f"[{last}][s{j}]overlay=enable='between(t,{s},{e})'[i{j+1}];")
        last = f'i{j+1}'
    fc += (f"[{last}]format=yuv420p[iv];"
           f"[0:a]atrim=0:{end},asetpts=PTS-STARTPTS,aformat=sample_rates=44100:channel_layouts=stereo,"
           f"afade=t=out:st={end-0.25}:d=0.25[ia];"
           f"[1:a]aformat=sample_rates=44100:channel_layouts=stereo[ba];"
           f"[iv][ia][1:v][ba]concat=n=2:v=1:a=1[v][a]")
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *inputs, '-filter_complex', fc, '-map', '[v]', '-map', '[a]',
                    '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
                    '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', out], check=True)

if __name__ == '__main__':
    main()

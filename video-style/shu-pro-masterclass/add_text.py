#!/usr/bin/env python3
"""Chèn lại toàn bộ chữ (font Jost – dáng hình học giống logo shu uemura) lên bản đã sửa.

- Lấy bản nền KHÔNG chữ (build.py --no-text), thay các đoạn bạn đã đổi cảnh bằng cảnh trong bản bạn sửa,
  rồi chèn chữ đồng nhất cho toàn video (không còn đoạn bị thiếu chữ).
python3 add_text.py --clean clean.mp4 --edited ban_sua.mov --ranges 708-803,871-913 \
    --beats beats.json --audio-from clean.mp4 --out final.mp4 [--jp]
"""
import argparse, json, os, subprocess, tempfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, 'fonts')
JOST = os.path.join(FONTS, 'Jost-VF.ttf')
MINCHO = os.path.join(FONTS, 'ShipporiMincho-Regular.ttf')
VOICE_AT_BEAT, INSERT_FRAMES = 24, 178     # khớp build.py (giọng nói chèn tại beat 24, dài 178 frame)

def font(weight, size, path=JOST):
    f = ImageFont.truetype(path, size)
    if path == JOST:
        f.set_variation_by_axes([weight])
    return f

def text_png(path, lines):
    """lines: (chữ, font, giãn chữ px, tâm y tính từ giữa khung)"""
    txt_layer = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(txt_layer)
    for txt, f, track, cy in lines:
        widths = [d.textlength(c, font=f) for c in txt]
        x = (W - sum(widths) - track * (len(txt) - 1)) / 2
        asc, desc = f.getmetrics()
        y = H / 2 + cy - (asc + desc) / 2
        for c, w in zip(txt, widths):
            d.text((x, y), c, font=f, fill=255); x += w + track
    shadow = txt_layer.filter(ImageFilter.GaussianBlur(10)).point(lambda v: min(255, int(v * 1.6)))
    img = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    img.paste((0, 0, 0, 120), (0, 0), shadow.point(lambda v: int(v * 0.55)))   # bóng mềm cho dễ đọc
    img.paste((255, 255, 255, 255), (0, 0), txt_layer)
    img.save(path)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--clean', required=True); ap.add_argument('--edited', required=True)
    ap.add_argument('--ranges', default='', help='các đoạn frame lấy từ bản sửa, vd 708-803,871-913')
    ap.add_argument('--beats', required=True); ap.add_argument('--audio-from', required=True)
    ap.add_argument('--jp', action='store_true', help='thêm dòng chữ Nhật シュウ ウエムラ ở màn kết')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    b = json.load(open(a.beats))
    cut = round(b[VOICE_AT_BEAT] * FPS) / FPS
    ins = INSERT_FRAMES / FPS
    T = lambda t: t if t < cut else t + ins       # đổi thời gian nhạc -> thời gian video
    dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0',
                                a.clean], capture_output=True, text=True).stdout)
    tmp = tempfile.mkdtemp(prefix='txt_')

    texts = {
        'logo':  [('shu uemura', font(300, 132), 4, 0)],
        'shu':   [('SHU', font(500, 230), 40, 0)],
        'pro':   [('PRO', font(500, 230), 40, 0)],
        'mc':    [('MASTER', font(500, 170), 26, -105), ('CLASS', font(500, 170), 26, 105)],
        'title': [('shu uemura', font(300, 70), 3, 560), ('SHU PRO MASTER CLASS', font(450, 46), 14, 645)],
        'end':   [('shu uemura', font(300, 150), 4, -70), ('SHU PRO MASTER CLASS', font(400, 44), 18, 80)],
    }
    if a.jp:
        texts['end'].append(('シュウ ウエムラ', font(0, 34, MINCHO), 18, 160))
    for k, v in texts.items():
        text_png(os.path.join(tmp, k + '.png'), v)

    overlays = [('logo', T(b[1]), T(b[12]) - 0.05, 0.4),
                ('logo', T(b[26]), T(b[28]), 0.0),
                ('shu', T(b[67]), T(b[68]), 0.0), ('pro', T(b[68]), T(b[69]), 0.0), ('mc', T(b[69]), T(b[70]), 0.0),
                ('title', T(b[70]), T(b[86]), 0.3),
                ('end', T(b[88]), dur, 0.25)]

    rng = [tuple(map(int, r.split('-'))) for r in a.ranges.split(',') if r]
    expr = '+'.join(f'between(n,{s},{e - 1})' for s, e in rng) or '0'
    inputs = ['-i', a.clean, '-i', a.edited, '-i', a.audio_from]
    fc = f"[1:v]scale={W}:{H},fps={FPS},setsar=1[ed];[0:v][ed]overlay=enable='{expr}'[b0];"
    last = 'b0'
    for j, (k, s, e, fd) in enumerate(overlays):
        inputs += ['-loop', '1', '-t', f'{dur:.3f}', '-i', os.path.join(tmp, k + '.png')]
        src = f'[{j + 3}:v]format=rgba'
        if fd:
            src += f',fade=t=in:st={s:.3f}:d={fd}:alpha=1,fade=t=out:st={e - fd:.3f}:d={fd}:alpha=1'
        fc += f"{src}[t{j}];[{last}][t{j}]overlay=enable='between(t,{s:.3f},{e:.3f})'[o{j}];"
        last = f'o{j}'
    fc += f"[{last}]format=yuv420p[v]"
    subprocess.run(['ffmpeg', '-v', 'error', '-y', *inputs, '-filter_complex', fc, '-map', '[v]', '-map', '2:a',
                    '-t', f'{dur:.3f}', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p',
                    '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', a.out], check=True)
    print('Xong:', a.out)

if __name__ == '__main__':
    main()

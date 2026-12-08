#!/usr/bin/env python3
"""Render a 9:16 "highend unboxing" style video from a JSON edit plan.

Style rules baked in (see ../SKILL.md):
  * every cut is a HARD cut (no crossfade, no zoom transition)
  * every overlay pops in / out on an exact frame (no fade, no slide)
  * text sits in the top ~25% of the frame, above the speaker's head

Usage:
  python3 render.py plan.json            # render
  python3 render.py plan.json --preview  # also writes a contact sheet PNG of the result

Requires: ffmpeg, ffprobe, Pillow.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "..", "assets", "fonts")
SERIF = os.path.join(FONTS, "PlayfairDisplay.ttf")
SERIF_ITALIC = os.path.join(FONTS, "PlayfairDisplay-Italic.ttf")
DIDONE = os.path.join(FONTS, "BodoniModa.ttf")
SANS = os.path.join(FONTS, "BeVietnamPro-SemiBold.ttf")


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(" ".join(cmd) + "\n" + r.stderr[-3000:])
        sys.exit(r.returncode)
    return r.stdout


def has_audio(path):
    out = run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
               "stream=index", "-of", "csv=p=0", path])
    return bool(out.strip())


def font(path, size, weight=None):
    f = ImageFont.truetype(path, int(size))
    if weight is not None:
        try:
            axes = f.get_variation_axes()
            vals = []
            for a in axes:
                name = a.get("name", b"")
                name = name.decode() if isinstance(name, bytes) else str(name)
                if name.lower().startswith("weight"):
                    vals.append(max(a["minimum"], min(a["maximum"], weight)))
                else:
                    vals.append(a.get("default", a["minimum"]))
            f.set_variation_by_axes(vals)
        except Exception:
            pass
    return f


def fit_font(path, text, target_w, weight=None, start=400):
    """Largest font size whose rendered width <= target_w."""
    size = start
    while size > 8:
        f = font(path, size, weight)
        l, t, r, b = f.getbbox(text)
        if r - l <= target_w:
            return f
        size -= 2
    return font(path, 8, weight)


def draw_centered(layer, text, f, cx, cy, fill, shadow=None):
    d = ImageDraw.Draw(layer)
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    x = cx - (r - l) / 2 - l
    y = cy - (b - t) / 2 - t
    if shadow:
        sh = Image.new("RGBA", layer.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((x, y + shadow["dy"]), text, font=f, fill=shadow["color"])
        sh = sh.filter(ImageFilter.GaussianBlur(shadow["blur"]))
        layer.alpha_composite(sh)
        d = ImageDraw.Draw(layer)
    d.text((x, y), text, font=f, fill=fill)
    return (x + l, y + t, x + r, y + b)


SOFT = {"dy": 3, "blur": 6, "color": (0, 0, 0, 90)}
# for bright/busy backgrounds (light ceilings, shop shelves): plan "shadow": "strong"
STRONG = {"dy": 3, "blur": 9, "color": (0, 0, 0, 170)}


def shadow_of(o):
    sh = o.get("shadow")
    if isinstance(sh, dict):                     # custom, e.g. a soft white glow behind dark text
        d = dict(SOFT); d.update(sh); d["color"] = tuple(d["color"]); return d
    return STRONG if sh == "strong" else SOFT


def overlay_title(W, H, o):
    """3-tier editorial title: light serif / BIG bold-italic serif / small serif tucked bottom-right."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    color = tuple(o.get("color", [255, 255, 255, 255]))
    y = o.get("y", 0.175)  # vertical centre of the main word, as fraction of H
    main_f = fit_font(SERIF_ITALIC, o["main"], W * o.get("main_width", 0.55), weight=800)
    box = draw_centered(img, o["main"], main_f, W / 2, H * y, color, shadow_of(o))
    mh = box[3] - box[1]
    if o.get("top"):
        top_f = fit_font(SERIF, o["top"], W * o.get("top_width", 0.34), weight=400)
        draw_centered(img, o["top"], top_f, W / 2, box[1] - mh * 0.30, color, shadow_of(o))
    if o.get("bottom"):
        bot_f = font(SERIF, top_f.size * 0.62 if o.get("top") else mh * 0.3, 400)
        d = ImageDraw.Draw(img)
        l, t, r, b = d.textbbox((0, 0), o["bottom"], font=bot_f)
        # right edge pokes slightly past "Highend", sitting on its baseline (overlap is intended)
        x = box[2] + W * 0.075 - (r - l) - l
        yy = box[3] - (b - t) * 0.85 - t
        sh = shadow_of(o)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(layer).text((x, yy + sh["dy"]), o["bottom"], font=bot_f, fill=sh["color"])
        img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(sh["blur"])))
        d = ImageDraw.Draw(img)
        d.text((x, yy), o["bottom"], font=bot_f, fill=color)
    return img


def overlay_product(W, H, o, part="both"):
    """Brand wordmark (dark, centred) + white sans product name below it."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    y_logo = o.get("y", 0.115)
    logo_bottom = H * y_logo
    # layout is computed on a scratch layer so the name sits in the same place
    # whether the logo is drawn on this layer or on its own (staggered) layer
    scratch = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if o.get("logo"):
        logo = Image.open(o["logo"]).convert("RGBA")
        w = int(W * o.get("logo_width", 0.40))
        logo = logo.resize((w, int(logo.height * w / logo.width)), Image.LANCZOS)
        x, yy = (W - w) // 2, int(H * y_logo - logo.height / 2)
        scratch.alpha_composite(logo, (x, yy))
        logo_bottom = yy + logo.height
    elif o.get("brand"):
        f = fit_font(DIDONE, o["brand"], W * o.get("logo_width", 0.40), weight=500)
        bcol = tuple(o.get("brand_color", [40, 38, 36, 255]))
        # light text gets a dark shadow, dark text a soft light halo -> readable on any background
        bsh = shadow_of(o) if sum(bcol[:3]) > 380 else {"dy": 0, "blur": 10, "color": (255, 255, 255, 170)}
        box = draw_centered(scratch, o["brand"], f, W / 2, H * y_logo, bcol, bsh if o.get("shadow") else None)
        logo_bottom = box[3]
    if part in ("both", "logo"):
        img.alpha_composite(scratch)
    if part in ("both", "name") and o.get("name"):
        size = W * o.get("name_size", 0.045)
        f = font(SANS, size)
        if f.getbbox(o["name"])[2] > W * 0.9:
            f = fit_font(SANS, o["name"], W * 0.9, start=int(size))
        draw_centered(img, o["name"], f, W / 2, logo_bottom + H * 0.028,
                      (255, 255, 255, 255), shadow_of(o))
    return img


def overlay_sticker(W, H, o):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    s = Image.open(o["image"]).convert("RGBA")
    w = int(W * o.get("w", 0.2))
    s = s.resize((w, int(s.height * w / s.width)), Image.LANCZOS)
    cx, cy = W * o.get("x", 0.3), H * o.get("y", 0.12)
    img.alpha_composite(s, (int(cx - s.width / 2), int(cy - s.height / 2)))
    return img


def overlay_caption(W, H, o):
    """Spoken-line caption. Wraps to max_width, centred; words wrapped in *stars* get the accent
    colour (keywords). y is the vertical centre of the block."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fp = o.get("font", SANS)                     # e.g. "Oswald.ttf" (+ "weight": 700) or "Inter-Light.otf"
    fp = fp if os.path.isabs(fp) else os.path.join(FONTS, fp)
    f = font(fp, W * o.get("size", 0.048), weight=o.get("weight"))
    base_col = tuple(o.get("color", [255, 255, 255, 255]))
    acc_col = tuple(o.get("accent", [255, 182, 222, 255]))
    # tokens: (word, accent?)
    toks, acc = [], False
    for part in o["text"].split("*"):
        for w in part.split():
            if toks and w[0] in ",.!?;:…)" :
                toks[-1] = (toks[-1][0] + w, toks[-1][1])   # punctuation sticks to the previous word
            else:
                toks.append((w, acc))
        acc = not acc
    d = ImageDraw.Draw(img)
    space = d.textlength(" ", font=f)
    maxw = W * o.get("max_width", 0.84)
    lines, cur, cw = [], [], 0.0
    for w, a in toks:
        ww = d.textlength(w, font=f)
        if cur and cw + space + ww > maxw:
            lines.append((cur, cw)); cur, cw = [], 0.0
        cw = cw + (space if cur else 0) + ww
        cur.append((w, a, ww))
    if cur:
        lines.append((cur, cw))
    asc, desc = f.getmetrics()
    lh = (asc + desc) * 1.12
    y = H * o.get("y", 0.64) - lh * len(lines) / 2
    sh = shadow_of(o)
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    for words, lw in lines:
        ax = W * o.get("x", 0.5)                 # horizontal anchor: centre, or left edge with "align": "left"
        x = ax if o.get("align") == "left" else ax - lw / 2
        for w, a, ww in words:
            sw, sc = (o.get("stroke") or [0, [0, 0, 0, 255]])        # outlined meme text: "stroke": [px, rgba]
            sd.text((x, y + sh["dy"]), w, font=f, fill=sh["color"], stroke_width=int(sw), stroke_fill=sh["color"])
            d.text((x, y), w, font=f, fill=acc_col if a else base_col, stroke_width=int(sw), stroke_fill=tuple(sc))
            x += ww + space
        y += lh
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if sh.get("spread"):                          # thicken the shadow into a halo before blurring
        shadow = shadow.filter(ImageFilter.MaxFilter(int(sh["spread"]) | 1))
    out.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(sh["blur"])))
    out.alpha_composite(img)
    if o.get("rotate"):                          # slanted "comment" text (degrees, + = counter-clockwise)
        out = out.rotate(float(o["rotate"]), resample=Image.BICUBIC, center=(W / 2, H * o.get("y", 0.64)))
    return out


def _anim_scale(u):
    """pop-in with overshoot: 0.5 -> 1.12 -> 0.97 -> 1.0 over ~0.32 s"""
    if u < 0.12:
        k = u / 0.12; return 0.5 + 0.62 * (1 - (1 - k) ** 2)
    if u < 0.24:
        return 1.12 - 0.15 * (u - 0.12) / 0.12
    if u < 0.32:
        return 0.97 + 0.03 * (u - 0.24) / 0.08
    return 1.0


def render_anim(im, kind, dur, fps, path):
    """Animated overlay -> short .mov (png codec, alpha). kind: 'bounce' (pop-in) | 'wobble' (pop-in + sway) | 'zoom' (hero reveal)."""
    import math
    w, h = im.size
    m = int(max(w, h) * {"wobble": 0.35, "zoom": 0.1, "slam": 0.7}.get(kind, 0.12)) + 4
    cw, ch = (w + 2 * m) & ~1, (h + 2 * m) & ~1
    n = max(1, round(dur * fps))
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{cw}x{ch}",
                           "-r", str(fps), "-i", "-", "-c:v", "png", "-pix_fmt", "rgba", path], stdin=subprocess.PIPE)
    for k in range(n):
        u = k / fps
        sc = _anim_scale(u)
        if kind == "zoom":                       # hero reveal: grows from small to full, then slow push-in
            k = min(1.0, u / 0.55); e = 1 + 2.2 * (k - 1) ** 3 + 1.2 * (k - 1) ** 2   # ease-out-back
            sc = (0.25 + 0.75 * e) * (1 + 0.06 * u / max(dur, 0.1))
        if kind == "slam":                       # crash-in: lands from 2.2x down to 1x with a tiny rebound
            sc = 2.2 - 1.3 * min(1, u / 0.09) if u < 0.09 else (0.9 + 0.1 * min(1, (u - 0.09) / 0.08))
        fr = im.resize((max(1, int(w * sc)), max(1, int(h * sc))), Image.LANCZOS)
        dy = 0
        if kind == "wobble":
            ang = 9 * math.sin(2 * math.pi * 1.8 * u) * math.exp(-u / 1.5)
            fr = fr.rotate(ang, resample=Image.BICUBIC, expand=True)
            dy = -6 * math.sin(2 * math.pi * 1.1 * u)
        a = min(1.0, u / 0.06)
        if a < 1:
            fr.putalpha(fr.getchannel("A").point(lambda v: int(v * a)))
        c = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        c.alpha_composite(fr, (int((cw - fr.width) / 2), int((ch - fr.height) / 2 + dy)))
        ff.stdin.write(c.tobytes())
    ff.stdin.close(); ff.wait()
    return m


def build_overlays(plan, W, H, fps, tmp):
    """Returns list of (png_path, start, end)."""
    out = []
    frame = 1.0 / fps
    for i, o in enumerate(plan.get("overlays", [])):
        s, e = float(o["start"]), float(o["end"])
        t = o["type"]
        if t == "movie":                         # pre-rendered transparent clip (png-codec .mov), placed at pixel x,y
            out.append((o["path"], s, e, int(o.get("x", 0)), int(o.get("y", 0))))
            continue
        if t == "title":
            imgs = [(overlay_title(W, H, o), s, e)]
        elif t == "product":
            st = o.get("stagger_frames", 1) * frame  # logo lands 1 frame before the name
            imgs = [(overlay_product(W, H, o, "logo"), s, e),
                    (overlay_product(W, H, o, "name"), s + st, e)]
        elif t == "sticker":
            imgs = [(overlay_sticker(W, H, o), s, e)]
        elif t == "caption":
            imgs = [(overlay_caption(W, H, o), s, e)]
        else:
            sys.exit(f"unknown overlay type: {t}")
        for j, (im, a, b) in enumerate(imgs):
            # crop to the visible pixels: overlaying a small PNG at x,y is many times faster than
            # compositing a full 1080x1920 frame per text/sticker
            bbox = im.getchannel("A").getbbox()
            if not bbox:
                continue
            x0, y0 = bbox[0] & ~1, bbox[1] & ~1
            crop = im.crop((x0, y0, bbox[2], bbox[3]))
            p = os.path.join(tmp, f"ov_{i}_{j}.png")
            crop.save(p)
            kind = o.get("anim")
            if kind in ("wobble", "zoom"):           # whole life animated
                mv = os.path.join(tmp, f"ov_{i}_{j}.mov")
                mg = render_anim(crop, kind, b - a, fps, mv)
                out.append((mv, a, b, x0 - mg, y0 - mg))
            elif kind in ("bounce", "slam") and b - a > 0.4:   # 0.35 s pop-in clip, then the static still
                mv = os.path.join(tmp, f"ov_{i}_{j}.mov")
                mg = render_anim(crop, kind, 0.35, fps, mv)
                out.append((mv, a, a + 0.35, x0 - mg, y0 - mg))
                out.append((p, a + 0.35, b, x0, y0))
            else:
                out.append((p, a, b, x0, y0))
    return out


def normalize_clip(c, idx, W, H, fps, tmp):
    src = c["src"]
    t_in, t_out = float(c.get("in", 0)), c.get("out")
    dst = os.path.join(tmp, f"clip_{idx:04d}.mov")
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
          f"setsar=1,fps={fps}")
    if c.get("crop_frac"):
        # punch into a region of the source (x, y, w, h as fractions) - e.g. a close-up from 4K footage
        x, y, w, h = c["crop_frac"]
        vf = f"crop=iw*{w}:ih*{h}:iw*{x}:ih*{y}," + vf
    if c.get("hflip"):
        vf = "hflip," + vf  # selfie-camera footage is mirrored: un-mirror so logos read correctly
    if c.get("speed"):
        vf += f",setpts=PTS/{float(c['speed'])}"
    stab_trf = None
    if c.get("stabilize"):
        # handheld B-roll: vidstab pass 1 (motion analysis) on exactly this segment, pass 2 applied below
        stab_trf = os.path.join(tmp, f"stab_{idx:04d}.trf")
        sd = (float(c["out"]) - t_in) if c.get("out") is not None else 30
        run(["ffmpeg", "-v", "error", "-y", "-ss", str(t_in), "-t", f"{sd + 0.2:.3f}", "-i", src, "-vf",
             vf + f",vidstabdetect=shakiness=6:accuracy=12:stepsize=6:result={stab_trf}", "-an", "-f", "null", "-"])
        sm = int(c.get("stab_smoothing", 18))
        vf += (f",vidstabtransform=input={stab_trf}:smoothing={sm}:optzoom=1:zoomspeed=0.2:interpol=bicubic"
               ",unsharp=5:5:0.5:5:5:0")
    if c.get("zoom") or c.get("punch"):
        # slow push-in / pull-out over the clip (Ken Burns) - keeps B-roll alive without a "transition"
        z0, z1 = c.get("zoom") or (1.0, 1.0)
        d = max((float(c["out"]) - t_in) / float(c.get("speed") or 1.0), 1.0 / fps)
        z = f"({z0}+({z1}-{z0})*min(t/{d:.3f},1))"
        for pt in c.get("punch", []):             # quick "zoom hit" at clip-relative times (fun emphasis)
            z += f"+0.07*gte(t,{pt:.3f})*exp(-(t-{pt:.3f})/0.2)*min((t-{pt:.3f})/0.05,1)"
        z = f"({z})"                               # keep the whole zoom factor grouped (punch terms included)
        vf += (f",scale=w='trunc({W}*{z}/2)*2':h='trunc({H}*{z}/2)*2':eval=frame,crop={W}:{H}")
    if c.get("eq"):
        vf += "," + c["eq"]           # per-clip exposure fix, e.g. "eq=gamma=1.3:saturation=1.05"
    if c.get("grade", True):
        # soft warm-neutral "beige daylight" look of the reference
        vf += ",eq=contrast=0.97:saturation=0.92:brightness=0.01,colorbalance=rm=0.03:bm=-0.03"
    # Every segment is cut to an exact whole number of frames, and its audio to exactly the
    # same length in PCM. (AAC intermediates get ~20 ms of padding per segment; across dozens of
    # 0.25 s montage shots that drifts the voice 0.5 s+ out of lip-sync.)
    speed = float(c.get("speed") or 1.0)
    src_dur = (float(t_out) if t_out is not None else float(run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src]))) - t_in
    n_frames = max(1, round(src_dur / speed * fps))
    n_samples = round(n_frames / fps * 48000)
    cmd = ["ffmpeg", "-y", "-v", "error", "-ss", str(t_in), "-t", f"{src_dur + 0.2:.3f}", "-i", src]
    audio = has_audio(src) and not c.get("mute")
    if not audio:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    af = []
    if audio and speed != 1.0:
        af.append(f"atempo={speed}")
    af += ["aresample=48000", "aformat=channel_layouts=stereo", "apad",
           f"atrim=end_sample={n_samples}", "asetpts=PTS-STARTPTS"]
    cmd += ["-vf", vf, "-af", ",".join(af), "-map", "0:v:0", "-map", "0:a:0" if audio else "1:a:0",
            "-frames:v", str(n_frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
            "-pix_fmt", "yuv420p", "-video_track_timescale", str(fps * 512), "-c:a", "pcm_s16le", dst]
    run(cmd)
    return dst


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    plan_path = sys.argv[1]
    preview = "--preview" in sys.argv
    with open(plan_path) as fh:
        plan = json.load(fh)
    base_dir = os.path.dirname(os.path.abspath(plan_path))

    def p(x):
        return x if os.path.isabs(x) else os.path.join(base_dir, x)

    for c in plan["clips"]:
        c["src"] = p(c["src"])
        c.setdefault("hflip", plan.get("hflip", False))
    for v in plan.get("voiceovers", []):
        v["src"] = p(v["src"])
    # "sfx" on an overlay = a sound the moment it pops in ("pop", "ding", "whoosh" or a file path)
    SFX = os.path.join(HERE, "..", "assets", "sfx")
    for o in plan.get("overlays", []):
        if o.get("sfx"):
            f = o["sfx"]
            f = os.path.join(SFX, f + ".wav") if os.path.exists(os.path.join(SFX, f + ".wav")) else p(f)
            plan.setdefault("voiceovers", []).append(
                {"src": f, "in": 0, "out": 5, "start": float(o["start"]) + float(o.get("sfx_offset", 0)),
                 "volume": o.get("sfx_volume", 0.35)})
    for o in plan.get("overlays", []):
        for k in ("logo", "image"):
            if o.get(k):
                o[k] = p(o[k])

    W, H = plan.get("width", 1080), plan.get("height", 1920)
    fps = plan.get("fps", 30)
    output = p(plan.get("output", "out.mp4"))
    tmp = tempfile.mkdtemp(prefix="hue_")
    try:
        # cache the (slow) cut + retouch base so text-only tweaks re-render in a fraction of the time
        import hashlib
        rcfg = None
        if plan.get("retouch"):
            rcfg = plan["retouch"] if isinstance(plan["retouch"], dict) else json.load(open(p(plan["retouch"])))
        key = hashlib.sha1(json.dumps([plan["clips"], rcfg, W, H, fps], sort_keys=True,
                                      default=str).encode()).hexdigest()[:16]
        cache_dir = os.path.join(base_dir, ".render_cache")
        cached = os.path.join(cache_dir, f"base_{key}.mov")
        if os.path.exists(cached) and not plan.get("no_cache"):
            print("using cached base", cached)
            base = cached
        else:
            parts = [normalize_clip(c, i, W, H, fps, tmp) for i, c in enumerate(plan["clips"])]
            lst = os.path.join(tmp, "list.txt")
            with open(lst, "w") as fh:
                fh.writelines(f"file '{x}'\n" for x in parts)
            base = os.path.join(tmp, "base.mov")
            run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst,
                 "-c", "copy", base])
            if rcfg:
                # face retouch runs on the clean base, before any text/sticker is composited
                sys.path.insert(0, HERE)
                import retouch
                rt = os.path.join(tmp, "base_rt.mov")
                retouch.process_video(base, rt, rcfg)
                base = rt
            os.makedirs(cache_dir, exist_ok=True)
            shutil.copy(base, cached)

        ovs = build_overlays(plan, W, H, fps, tmp)
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", base]
        for png, a, b, *_ in ovs:
            # each still only exists for its own on-screen time (shifted into place below)
            if png.endswith(".mov"):
                cmd += ["-c:v", "png", "-i", png]          # animated overlay (keeps alpha)
            else:
                cmd += ["-loop", "1", "-framerate", str(fps), "-t", f"{max(b - a, 1.0 / fps):.3f}", "-i", png]
        music = plan.get("music")
        if music:
            cmd += ["-stream_loop", "-1", "-i", p(music)]
        # voiceovers: audio taken from a source file and laid over muted montage clips
        vos = plan.get("voiceovers", [])
        for v in vos:
            cmd += ["-ss", str(v["in"]), "-to", str(v["out"]), "-i", p(v["src"])]
        chain, last = [], "0:v"
        for k, (_, a, b, ox, oy) in enumerate(ovs, start=1):
            nxt = f"v{k}"
            chain.append(f"[{k}:v]setpts=PTS+{a:.3f}/TB[s{k}];[{last}][s{k}]overlay={ox}:{oy}:eof_action=pass:"
                         f"enable='between(t,{a:.3f},{b - 0.5 / fps:.3f})'[{nxt}]")
            last = nxt
        if not chain:
            chain.append("[0:v]null[v0]")
            last = "v0"
        mix = ["[0:a]"]
        nxt_in = len(ovs) + 1
        if music:
            vol = plan.get("music_volume", 0.12)
            chain.append(f"[{nxt_in}:a]volume={vol}[bg]")
            mix.append("[bg]")
            nxt_in += 1
        for k, v in enumerate(vos):
            ms = int(round(float(v["start"]) * 1000))
            pre = (v["af"] + ",") if v.get("af") else ""   # e.g. denoise / presence EQ / leveller
            chain.append(f"[{nxt_in + k}:a]{pre}aresample=48000,aformat=channel_layouts=stereo,"
                         f"volume={v.get('volume', 1.0)},adelay={ms}|{ms}[vo{k}]")
            mix.append(f"[vo{k}]")
        if len(mix) > 1:
            chain.append("".join(mix) + f"amix=inputs={len(mix)}:duration=first:"
                         "dropout_transition=0:normalize=0[amx]")
        else:
            chain.append("[0:a]anull[amx]")
        # TikTok/Reels play back around -14 LUFS; phone voice recordings are often far quieter
        if plan.get("loudnorm", True):
            pre = (plan["master_af"] + ",") if plan.get("master_af") else ""   # e.g. dynaudnorm to lift quiet talk
            chain.append(f"[amx]{pre}loudnorm=I={plan.get('loudness', -14)}:TP=-1.0:LRA=11,aresample=48000[aout]")
        else:
            chain.append("[amx]anull[aout]")
        amap = "[aout]"
        cmd += ["-filter_complex", ";".join(chain), "-map", f"[{last}]", "-map", amap,
                "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", output]
        run(cmd)
        print("wrote", output)
        if preview:
            sheet = os.path.splitext(output)[0] + "_sheet.jpg"
            run(["ffmpeg", "-y", "-v", "error", "-i", output, "-vf",
                 "fps=2,scale=180:-1,drawtext=text='%{pts\\:flt}':fontcolor=red:fontsize=14:x=4:y=4,"
                 "tile=8x6", "-frames:v", "1", sheet])
            print("wrote", sheet)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""歌词视频代码渲染工作流 — PIL + ffmpeg, 无积分消耗, 本地不限量

用法: python3 render_lyric_video.py config.json
config 字段见 config.example.json / README.md
歌词文本必须用用户确认的原文(含外语), 自动转写只用于定位时间, 不上字幕。
"""
import json, math, os, random, subprocess, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

CFG = json.load(open(sys.argv[1], encoding="utf-8"))
def expand(p): return os.path.expanduser(p)

W = CFG.get("width", 1280); H = CFG.get("height", 720); FPS = CFG.get("fps", 24)
START = CFG["start"]; END = CFG["end"]; DUR = END - START
AUDIO = expand(CFG["audio"]); OUT = expand(CFG["output"])
TITLE = CFG.get("title", ""); SUBTITLE = CFG.get("subtitle", ""); TAG = CFG.get("tag", "")
LINES = [tuple(x) for x in CFG["lines"]]          # [开始,结束,歌词,释义,声部] 原曲绝对秒
SCENES = CFG["scenes"]                            # [{"image":..., "from":秒, "to":秒}] 相对样片
GLOW = CFG.get("glow")                            # {"x":0.63,"y":0.27} 或 null

SERIF = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"
SERIF_R = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc"
SANS = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"
SANS_R = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"
def font(p, s): return ImageFont.truetype(p, s)
COLORS = {"女声": (255, 214, 150), "男声": (170, 205, 255), "合唱": (255, 240, 210)}

random.seed(CFG.get("seed", 72))
STARS = [(random.random(), random.random()*0.55, random.uniform(0.6, 2.2), random.uniform(0, 6.28)) for _ in range(140)]
DUST = [(random.random(), random.random(), random.uniform(0.5, 1.6), random.uniform(0, 6.28)) for _ in range(60)]

def load_scene(path):
    im = Image.open(expand(path)).convert("RGB")
    scale = max(1600 / im.width, 900 / im.height)
    return im.resize((int(im.width*scale), int(im.height*scale)), Image.LANCZOS)
SCENE_IMGS = [load_scene(s["image"]) for s in SCENES]

vig = Image.new("L", (W, H), 0)
ImageDraw.Draw(vig).ellipse([-W*0.35, -H*0.45, W*1.35, H*1.45], fill=255)
vig = vig.filter(ImageFilter.GaussianBlur(120))
black = Image.new("RGB", (W, H), (2, 4, 14))

def kenburns(im, t, dur, z0=1.0, z1=1.14, pan=0.0):
    p = max(0.0, min(1.0, t / max(dur, 0.01)))
    z = z0 + (z1 - z0) * p
    cw = min(int(W / z * 1.25), im.width); ch = min(int(H / z * 1.25), im.height)
    # 竖屏时按高度适配
    if cw * H > ch * W: cw = int(ch * W / H)
    else: ch = int(cw * H / W)
    cx = im.width // 2 + int(pan * p); cy = im.height // 2
    x0 = max(0, min(im.width - cw, cx - cw // 2)); y0 = max(0, min(im.height - ch, cy - ch // 2))
    return im.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS)

def ease(x):
    x = max(0.0, min(1.0, x)); return x * x * (3 - 2 * x)

def centered(d, text, y, fnt, fill, stroke=2):
    b = d.textbbox((0, 0), text, font=fnt, stroke_width=stroke)
    d.text(((W - (b[2]-b[0])) / 2 - b[0], y), text, font=fnt, fill=fill,
           stroke_width=stroke, stroke_fill=(5, 8, 24, fill[3] if len(fill) > 3 else 255))

def background(t):
    frame = None
    for i, s in enumerate(SCENES):
        if s["from"] - 3 <= t <= s["to"] + 3:
            f = kenburns(SCENE_IMGS[i], t - s["from"], s["to"] - s["from"],
                         1.0, 1.14, pan=-40 if i % 2 == 0 else 30)
            if frame is None:
                frame = f
            else:
                frame = Image.blend(frame, f, ease((t - (s["from"] - 1.5)) / 3.0))
    if frame is None:
        frame = kenburns(SCENE_IMGS[-1], t, DUR)
    frame = ImageEnhance.Brightness(frame).enhance(0.92)
    return Image.composite(frame, black, vig.point(lambda v: int(v * 0.82 + 46)))

def render_frame(t):
    at = START + t
    frame = background(t)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    for sx, sy, r, ph in STARS:
        a = int(90 + 80 * math.sin(t * 1.7 + ph))
        if a > 0: d.ellipse([sx*W-r, sy*H-r, sx*W+r, sy*H+r], fill=(255, 240, 200, a))
    for sx, sy, r, ph in DUST:
        x = (sx + t * 0.004) % 1.0; y = sy + 0.01 * math.sin(t * 0.6 + ph)
        a = int(50 + 40 * math.sin(t + ph))
        if a > 0: d.ellipse([x*W-r, y*H-r, x*W+r, y*H+r], fill=(200, 220, 255, a))
    if GLOW:
        gr = 300 + 26 * math.sin(t * 0.9)
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([GLOW["x"]*W-gr, GLOW["y"]*H-gr, GLOW["x"]*W+gr, GLOW["y"]*H+gr],
                                     fill=(255, 220, 150, 34))
        overlay = Image.alpha_composite(overlay, glow.filter(ImageFilter.GaussianBlur(90)))
        d = ImageDraw.Draw(overlay)
    if TITLE and t < 3.4:
        a = ease(t / 0.8) * (1 - ease((t - 2.6) / 0.8))
        if a > 0:
            centered(d, TITLE, int(H*0.17), font(SERIF, 84), (255, 238, 205, int(255*a)), 3)
            if SUBTITLE: centered(d, SUBTITLE, int(H*0.32), font(SANS_R, 30), (200, 220, 255, int(220*a)))
            if TAG: centered(d, TAG, int(H*0.39), font(SERIF_R, 30), (255, 214, 150, int(220*a)))
    for (ls, le, text, sub, who) in LINES:
        if ls - 0.35 <= at <= le + 0.25:
            local, span = at - ls, le - ls
            alpha = ease(local / 0.45 + 0.78) if local < 0.45 else 1.0
            if at > le - 0.3: alpha *= max(0.0, (le + 0.25 - at) / 0.55)
            rise = int(14 * (1 - ease((local + 0.35) / 0.8)))
            is_foreign = any('\u0400' <= c <= '\u04FF' for c in text)
            fnt = font(SANS, 58) if is_foreign else font(SERIF, 60)
            col = COLORS.get(who, (255, 240, 210))
            y = H - 210 + rise
            for i in range(150):
                d.line([(0, H-150+i), (W, H-150+i)], fill=(3, 6, 20, int(120*alpha*(i/150)**1.5)))
            centered(d, f"· {who} ·", y - 52, font(SERIF_R, 26), (*col, int(200*alpha)))
            b = d.textbbox((0, 0), text, font=fnt, stroke_width=2)
            tw = b[2] - b[0]; x = (W - tw) / 2 - b[0]
            d.text((x, y), text, font=fnt, fill=(235, 240, 255, int(255*alpha)),
                   stroke_width=2, stroke_fill=(5, 8, 24, int(255*alpha)))
            prog = max(0.0, min(1.0, local / span))
            if prog > 0:
                hl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                ImageDraw.Draw(hl).text((x, y), text, font=fnt, fill=(*col, int(255*alpha)),
                                        stroke_width=2, stroke_fill=(5, 8, 24, int(255*alpha)))
                mask = Image.new("L", (W, H), 0)
                ImageDraw.Draw(mask).rectangle([0, 0, (W-tw)/2 + tw*prog, H], fill=255)
                hl.putalpha(Image.composite(hl.getchannel("A"), Image.new("L", (W, H), 0), mask))
                overlay = Image.alpha_composite(overlay, hl); d = ImageDraw.Draw(overlay)
            if sub:
                centered(d, sub, y + 82, font(SERIF_R, 30), (210, 225, 250, int(215*alpha)))
            break
    bar = 46 if W >= H else 0
    if bar:
        d.rectangle([0, 0, W, bar], fill=(0, 0, 0, 255))
        d.rectangle([0, H-bar, W, H], fill=(0, 0, 0, 255))
    fade = 1.0
    if t < 0.8: fade = t / 0.8
    if t > DUR - 1.2: fade = max(0.0, (DUR - t) / 1.2)
    out = Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")
    return Image.blend(black, out, fade) if fade < 1.0 else out

def main():
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-ss", str(START), "-t", str(DUR), "-i", AUDIO,
           "-filter_complex", "[1:a]afade=t=in:st=0:d=0.8,afade=t=out:st=%.2f:d=1.2[a]" % (DUR-1.2),
           "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", OUT]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total = int(DUR * FPS)
    for i in range(total):
        proc.stdin.write(render_frame(i / FPS).tobytes())
        if i % 240 == 0: print(f"{i}/{total}", flush=True)
    proc.stdin.close(); proc.wait()
    print("done", OUT, proc.returncode)

if __name__ == "__main__":
    main()

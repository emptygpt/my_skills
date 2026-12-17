#!/usr/bin/env python3
"""把出好的格子图合成成片：16:9 字幕帧、评级牌、AI 标注、联系表、竖版条漫、带推拉镜头的视频。

用法:
  python3 compose.py storyboard.json --panels panels/ --out output/ [--no-video] [--no-ai-label]

panels/ 里按格子编号放图：P01.png / P01.jpg / P01.webp ...
某格没有图时，用「分镜占位图」顶上（米黄纸底 + 镜头 + 动作说明），整条片子照样能出，
方便先看节奏（animatic），评审工具会把这些格子列进「待出图」。

输出:
  output/frames/P01_1.jpg ...   每句字幕一帧（发朋友圈 / 做漫画页用）
  output/contact_sheet.jpg      所有格子缩略图一页，评审时看整体
  output/strip.jpg              竖版条漫（宽 1080）
  output/video.mp4              每格按 duration_s 播放，缓推镜头，字幕按句切换
  output/compose_log.json       每格用的是真图还是占位
"""
import argparse, glob, json, os, random, shutil, subprocess, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1920, 1080
# 中文字体：先看环境变量 COMIC_FONT，再按常见路径找（Linux / Windows / macOS）
FONT_CANDIDATES = [
    os.environ.get("COMIC_FONT", ""),
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/simhei.ttf",
    "/System/Library/Fonts/PingFang.ttc",
]
FONT = next((f for f in FONT_CANDIDATES if f and os.path.exists(f)), None)
PAPER = (240, 225, 202)
INK = (78, 64, 50)          # 深褐，字幕描边 / 评级牌底
CREAM = (245, 233, 210)
SUB_SIZE = 64               # 1080p 下约 6% 画面高
SUB_STROKE = 4
SUB_BOTTOM = int(H * 0.08)


def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except (OSError, TypeError):
        return ImageFont.load_default()


def find_panel(panel_dir, pid):
    for ext in ("png", "jpg", "jpeg", "webp"):
        p = os.path.join(panel_dir, f"{pid}.{ext}")
        if os.path.exists(p):
            return p
    return None


def cover(img, w=W, h=H):
    """等比放大后居中裁切到 w×h（不拉伸）。"""
    img = img.convert("RGB")
    s = max(w / img.width, h / img.height)
    img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    l, t = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((l, t, l + w, t + h))


def placeholder(p):
    """分镜占位图：纸底、铅笔框、镜头和动作说明。只用来看节奏，不是成品。"""
    rnd = random.Random(p["id"])
    img = Image.new("RGB", (W, H), PAPER)
    noise = Image.effect_noise((W, H), 18).convert("L")
    img = Image.composite(img, Image.new("RGB", (W, H), (226, 208, 182)), noise.point(lambda v: 255 if v > 120 else 200))
    d = ImageDraw.Draw(img)
    for i in range(3):  # 手抖铅笔框
        o = 60 + rnd.randint(-4, 4)
        d.rectangle([o + i, o + i, W - o - i, H - o - i], outline=(150, 130, 110))
    d.text((110, 100), f"{p['id']}  {p.get('shot','')}  {p.get('camera','')}", font=font(56), fill=INK)
    d.text((110, 190), "分镜占位 · 待出图", font=font(40), fill=(150, 110, 80))
    words, line, y = p.get("action", ""), "", 640
    for ch in words:
        line += ch
        if len(line) >= 26:
            d.text((110, y), line, font=font(44), fill=(95, 80, 64)); y += 64; line = ""
    if line:
        d.text((110, y), line, font=font(44), fill=(95, 80, 64))
    return img.filter(ImageFilter.GaussianBlur(0.6))


def rating_plate(img, text):
    """评级牌：深褐底、米白大字、上方一根刻度尺。放画面中央偏上。"""
    d = ImageDraw.Draw(img)
    f = font(150)
    bw, bh = d.textbbox((0, 0), text, font=f)[2:]
    pw, ph = bw + 140, bh + 110
    x, y = (W - pw) // 2, int(H * 0.30)
    plate = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    pd = ImageDraw.Draw(plate)
    pd.rounded_rectangle([0, 0, pw - 1, ph - 1], radius=18, fill=INK + (235,), outline=(176, 141, 87, 255), width=4)
    pd.text(((pw - bw) // 2, (ph - bh) // 2 - 12), text, font=f, fill=CREAM)
    img.paste(plate, (x, y), plate)
    ry = y - 40  # 刻度尺
    d.line([x, ry, x + pw, ry], fill=CREAM, width=4)
    for i in range(0, pw + 1, pw // 20):
        d.line([x + i, ry, x + i, ry - (22 if i % (pw // 4) < pw // 20 else 12)], fill=CREAM, width=3)
    return img


def ai_label(img):
    d = ImageDraw.Draw(img)
    t = "本视频含AI生成内容"
    d.text((W - 40, 34), t, font=font(30), fill=(255, 255, 255), anchor="ra", stroke_width=2, stroke_fill=INK)
    return img


def subtitle_layer(text):
    """透明字幕层：粗白字、深褐描边、底部居中。"""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.text((W // 2, H - SUB_BOTTOM), text, font=font(SUB_SIZE), fill=(255, 255, 255),
           anchor="md", stroke_width=SUB_STROKE, stroke_fill=INK)
    return layer


def kenburns_clip(base_png, subs, dur, out_mp4, camera, fps=25):
    n = max(1, int(dur * fps))
    zoom = {"缓推": "min(zoom+0.0009,1.10)", "缓拉": "if(eq(on,0),1.10,max(zoom-0.0009,1.0))"}.get(camera, "min(zoom+0.0004,1.04)")
    pan_x = "iw/2-(iw/zoom/2)"
    if camera == "横移":
        pan_x = f"(iw-iw/zoom)*on/{n}"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", base_png]
    for s, _, _ in subs:
        cmd += ["-loop", "1", "-i", s]
    fc = [f"[0]scale=2880:-1,zoompan=z='{zoom}':x='{pan_x}':y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps={fps}[v0]"]
    for i, (_, a, b) in enumerate(subs, 1):
        fc.append(f"[v{i-1}][{i}]overlay=0:0:enable='between(t,{a:.2f},{b:.2f})'[v{i}]")
    cmd += ["-filter_complex", ";".join(fc), "-map", f"[v{len(subs)}]", "-t", f"{dur}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(fps), out_mp4]
    subprocess.run(cmd, check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("storyboard")
    ap.add_argument("--panels", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--no-video", action="store_true")
    ap.add_argument("--no-ai-label", action="store_true")
    a = ap.parse_args()
    base_dir = os.path.dirname(os.path.abspath(a.storyboard))
    panel_dir = a.panels or os.path.join(base_dir, "panels")
    out = a.out or os.path.join(base_dir, "output")
    sb = json.load(open(a.storyboard, encoding="utf-8"))
    os.makedirs(os.path.join(out, "frames"), exist_ok=True)
    tmp = os.path.join(out, "_tmp"); os.makedirs(tmp, exist_ok=True)
    log, thumbs, strip_imgs, clips = [], [], [], []
    for p in sb["panels"]:
        pid = p["id"]
        src = find_panel(panel_dir, pid)
        base = cover(Image.open(src)) if src else placeholder(p)
        if p.get("ui_overlay", {}).get("type") == "rating_plate":
            base = rating_plate(base, p["ui_overlay"]["text"])
        if not a.no_ai_label:
            base = ai_label(base)
        base_png = os.path.join(tmp, f"{pid}_base.png"); base.save(base_png)
        subs = p.get("subtitle", []) or [""]
        dur = float(p.get("duration_s", 3))
        seg = dur / len(subs)
        sub_files = []
        for i, s in enumerate(subs, 1):
            layer = subtitle_layer(s)
            frame = base.convert("RGBA"); frame.alpha_composite(layer)
            frame.convert("RGB").save(os.path.join(out, "frames", f"{pid}_{i}.jpg"), quality=92)
            lp = os.path.join(tmp, f"{pid}_sub{i}.png"); layer.save(lp)
            sub_files.append((lp, (i - 1) * seg, i * seg))
        last = frame.convert("RGB")
        thumbs.append((pid, last.resize((480, 270))))
        strip_imgs.append(last.resize((1080, 608)))
        if not a.no_video:
            c = os.path.join(tmp, f"{pid}.mp4")
            kenburns_clip(base_png, sub_files, dur, c, p.get("camera", ""))
            clips.append(c)
        log.append({"id": pid, "image": os.path.relpath(src, base_dir) if src else None,
                    "placeholder": src is None, "subtitles": len(subs), "duration_s": dur})
        print(f"{pid}: {'真图 ' + os.path.basename(src) if src else '占位图'}，{len(subs)} 句字幕，{dur}s")
    # 联系表
    cols = 4; rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 500 + 20, rows * 320 + 20), PAPER)
    sd = ImageDraw.Draw(sheet)
    for i, (pid, t) in enumerate(thumbs):
        x, y = 20 + (i % cols) * 500, 20 + (i // cols) * 320
        sheet.paste(t, (x, y)); sd.text((x, y + 275), pid, font=font(28), fill=INK)
    sheet.save(os.path.join(out, "contact_sheet.jpg"), quality=90)
    # 竖版条漫
    strip = Image.new("RGB", (1080, sum(i.height + 24 for i in strip_imgs) + 24), (250, 245, 236))
    y = 24
    for im in strip_imgs:
        strip.paste(im, (0, y)); y += im.height + 24
    strip.save(os.path.join(out, "strip.jpg"), quality=88)
    if clips:
        lst = os.path.join(tmp, "list.txt")
        with open(lst, "w") as f:
            f.writelines(f"file '{c}'\n" for c in clips)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                        "-c", "copy", os.path.join(out, "video.mp4")], check=True)
    json.dump({"panels": log}, open(os.path.join(out, "compose_log.json"), "w"), ensure_ascii=False, indent=1)
    shutil.rmtree(tmp)
    n_ph = sum(1 for l in log if l["placeholder"])
    print(f"完成：{len(log)} 格，其中占位 {n_ph} 格 → {out}")


if __name__ == "__main__":
    main()

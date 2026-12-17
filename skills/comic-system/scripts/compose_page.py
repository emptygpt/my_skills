#!/usr/bin/env python3
"""把几张单格图排成一页漫画：分格、黑框、留白槽、对话气泡、旁白框、拟声字。

用法：python3 compose_page.py page.json [--out page.jpg]

page.json 结构（坐标都是像素，气泡坐标相对所在格子的左上角）：
{
  "size": [1600, 2400], "margin": 48, "paper": "#F3EAD8",
  "panels": [
    {"id": "a", "image": "a.png", "rect": [x, y, w, h], "focus": [0.5, 0.5],
     "items": [
       {"type": "caption", "text": "……", "at": [x, y], "width": 520},
       {"type": "speech",  "text": "……", "at": [x, y], "width": 360, "tail": [x, y]},
       {"type": "shout",   "text": "……", "at": [x, y], "width": 360, "tail": [x, y]},
       {"type": "thought", "text": "……", "at": [x, y], "width": 200},
       {"type": "sfx", "text": "嗡——", "at": [x, y], "size": 160, "angle": -8, "fill": "#F2C14E"}
     ]}
  ]
}
"flip": true 左右镜像（痣画反了、人物朝向越轴时用）。
image 找不到时画占位格，方便先排版再出图。focus 是裁切时保留的重心（0~1）。
"""
import argparse, json, math, os, random
from PIL import Image, ImageDraw, ImageFont, ImageFilter

# 中文字体：先看环境变量 COMIC_FONT，再按常见路径找（Linux / Windows / macOS）
FONT_CANDIDATES = [
    os.environ.get("COMIC_FONT", ""),
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/simhei.ttf",
    "/System/Library/Fonts/PingFang.ttc",
]
FONT = next((f for f in FONT_CANDIDATES if f and os.path.exists(f)), None)
INK = (28, 22, 18)
BORDER = 6


def font(size):
    return ImageFont.truetype(FONT, size) if FONT else ImageFont.load_default()


def cover(im, w, h, focus=(0.5, 0.5)):
    """等比放大铺满 w×h，按 focus 裁切。"""
    s = max(w / im.width, h / im.height)
    im = im.resize((math.ceil(im.width * s), math.ceil(im.height * s)), Image.LANCZOS)
    x = int((im.width - w) * focus[0])
    y = int((im.height - h) * focus[1])
    return im.crop((x, y, x + w, y + h))


def placeholder(w, h, label):
    im = Image.new("RGB", (w, h), (236, 226, 206))
    d = ImageDraw.Draw(im)
    d.text((w // 2, h // 2), f"格 {label} · 待出图", font=font(48), fill=(150, 130, 105), anchor="mm")
    return im


def wrap(text, f, width):
    """中文折行：按需要的行数把字平均分到每行（不出现一长一短），行首不放标点；\n 强制换行。"""
    PUNCT = "，。！？、；：…）」』”"
    lines = []
    for para in text.split("\n"):
        total = f.getlength(para)
        n = max(1, math.ceil(total / width))
        per = math.ceil(len(para) / n)
        chunks, i = [], 0
        while i < len(para):
            j = min(len(para), i + per)
            while j < len(para) and para[j] in PUNCT:  # 标点跟着上一行走
                j += 1
            chunks.append(para[i:j])
            i = j
        lines += chunks or [""]
    return lines


def text_block(lines, f, spacing):
    h = sum(f.getbbox(l or "字")[3] - f.getbbox(l or "字")[1] for l in lines) + spacing * (len(lines) - 1)
    w = max(f.getlength(l) for l in lines)
    return w, h


def draw_lines(d, lines, f, cx, top, spacing, fill):
    y = top
    for l in lines:
        bb = f.getbbox(l or "字")
        d.text((cx, y - bb[1]), l, font=f, fill=fill, anchor="ma")
        y += bb[3] - bb[1] + spacing


def fit(c, r, lo, hi, m=14):
    """把中心 c（半径 r）挪进 [lo, hi]，留 m 边距；放不下就居中。"""
    if hi - lo < 2 * (r + m):
        return (lo + hi) / 2
    return min(max(c, lo + r + m), hi - r - m)


def bubble(layer, item, ox, oy, kind, bounds=None):
    d = ImageDraw.Draw(layer)
    size = item.get("size", 40 if kind != "shout" else 46)
    f = font(size)
    lines = wrap(item["text"], f, item.get("width", 360))
    tw, th = text_block(lines, f, 10)
    cx, cy = ox + item["at"][0], oy + item["at"][1]
    rx, ry = tw / 2 + size * 1.25, th / 2 + size * 0.95
    if bounds and not item.get("free"):  # 自动收进格子里，防止气泡出格被页边切掉
        k = 1.18 if kind == "shout" else 1.0
        cx = fit(cx, rx * k, bounds[0], bounds[2])
        cy = fit(cy, ry * k + (40 if kind == "thought" else 0), bounds[1], bounds[3])
    box = (cx - rx, cy - ry, cx + rx, cy + ry)
    if kind == "shout":  # 爆炸框：锯齿多边形
        pts, n = [], 22
        for i in range(n * 2):
            a = math.pi * i / n
            k = 1.18 if i % 2 == 0 else 0.92
            pts.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
        d.polygon(pts, fill="white", outline=INK)
        d.line(pts + [pts[0]], fill=INK, width=5, joint="curve")
    elif kind == "thought":
        d.ellipse(box, fill="white", outline=INK, width=3)
        for i, r in enumerate((14, 9)):
            px, py = cx - rx * 0.6 - i * 26, cy + ry + 12 + i * 22
            d.ellipse((px - r, py - r, px + r, py + r), fill="white", outline=INK, width=3)
    else:
        d.ellipse(box, fill="white", outline=INK, width=5)
    if "tail" in item:  # 尾巴：从气泡指向说话人，长度封顶，盖住气泡边线接得自然
        tx, ty = ox + item["tail"][0], oy + item["tail"][1]
        ang = math.atan2(ty - cy, tx - cx)
        edge = math.hypot(rx * math.cos(ang), ry * math.sin(ang))
        dist = min(math.hypot(tx - cx, ty - cy), edge + item.get("tail_len", 80))
        tx, ty = cx + dist * math.cos(ang), cy + dist * math.sin(ang)
        base = 0.16
        p1 = (cx + rx * 0.88 * math.cos(ang - base), cy + ry * 0.88 * math.sin(ang - base))
        p2 = (cx + rx * 0.88 * math.cos(ang + base), cy + ry * 0.88 * math.sin(ang + base))
        d.polygon([p1, (tx, ty), p2], fill="white")
        w = 5 if kind != "thought" else 3
        d.line([p1, (tx, ty)], fill=INK, width=w)
        d.line([p2, (tx, ty)], fill=INK, width=w)
    draw_lines(d, lines, f, cx, cy - th / 2, 10, INK)


def caption(layer, item, ox, oy, bounds=None):
    d = ImageDraw.Draw(layer)
    f = font(item.get("size", 34))
    lines = wrap(item["text"], f, item.get("width", 520))
    tw, th = text_block(lines, f, 10)
    x, y = ox + item["at"][0], oy + item["at"][1]
    pad = 18
    if bounds and item.get("style", "box") != "plain":
        x = max(bounds[0] + 14, min(x, bounds[2] - tw - pad * 2 - 14 - (14 if item.get("style") == "title" else 0)))
        y = max(bounds[1] + 14, min(y, bounds[3] - th - pad * 2 - 14))
    style = item.get("style", "box")
    color = INK
    if style == "box":
        d.rectangle((x, y, x + tw + pad * 2, y + th + pad * 2), fill=(250, 240, 205), outline=INK, width=4)
    elif style == "title":  # 章名横条：墨底金字，左侧一道朱红
        d.rectangle((x, y, x + tw + pad * 2 + 14, y + th + pad * 2), fill=INK)
        d.rectangle((x, y, x + 12, y + th + pad * 2), fill=(178, 34, 34))
        x += 14
        color = (242, 193, 78)
    elif style == "dark":
        d.rectangle((x, y, x + tw + pad * 2, y + th + pad * 2), fill=INK)
        color = (246, 238, 222)
    else:  # plain：直接写在纸面留白上，条漫常用；center 时每行以 at.x 居中
        pad = 0
        if item.get("center"):
            yy = y
            for l in lines:
                bb = f.getbbox(l or "字")
                d.text((x, yy - bb[1]), l, font=f, fill=color, anchor="ma")
                yy += bb[3] - bb[1] + 10
            return
    yy = y + pad
    for l in lines:
        bb = f.getbbox(l or "字")
        d.text((x + pad, yy - bb[1]), l, font=f, fill=color)
        yy += bb[3] - bb[1] + 10


def sfx(page, item, ox, oy):
    size = item.get("size", 150)
    f = font(size)
    text = item["text"]
    w = int(f.getlength(text)) + size
    h = int(size * 1.6)
    t = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(t)
    fill = item.get("fill", "#F2C14E")
    d.text((size // 2, h // 2), text, font=f, fill=fill, anchor="lm",
           stroke_width=max(6, size // 14), stroke_fill=INK)
    t = t.rotate(item.get("angle", -8), expand=True, resample=Image.BICUBIC)
    page.alpha_composite(t, (int(ox + item["at"][0] - t.width / 2), int(oy + item["at"][1] - t.height / 2)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("page")
    ap.add_argument("--out")
    a = ap.parse_args()
    spec = json.load(open(a.page, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(a.page))
    W, H = spec.get("size", [1600, 2400])
    page = Image.new("RGBA", (W, H), spec.get("paper", "#F3EAD8"))
    # 纸纹
    rnd = random.Random(7)
    noise = Image.effect_noise((W // 4, H // 4), 18).resize((W, H)).filter(ImageFilter.GaussianBlur(2))
    page = Image.blend(page, Image.merge("RGBA", [noise.point(lambda v: 200 + v // 5)] * 3 + [Image.new("L", (W, H), 255)]), 0.08)
    d = ImageDraw.Draw(page)
    used = []
    for p in spec["panels"]:
        if "poly" in p:  # 斜格：按多边形外接框裁图，再用多边形遮罩贴上
            xs = [q[0] for q in p["poly"]]; ys = [q[1] for q in p["poly"]]
            p["rect"] = [min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)]
        x, y, w, h = p["rect"]
        path = os.path.join(base, p.get("image", ""))
        if p.get("image") and os.path.exists(path):
            src = Image.open(path).convert("RGB")
            t = p.get("trim", 8)  # 截图边缘常带一圈浅色细边，先切掉
            if t:
                src = src.crop((t, t, src.width - t, src.height - t))
            if p.get("flip"):  # 左右镜像：修正痣、伤疤等在错误一侧的问题，或保持 180° 轴线
                src = src.transpose(Image.FLIP_LEFT_RIGHT)
            im = cover(src, w, h, p.get("focus", (0.5, 0.5)))
            used.append(p["image"])
        else:
            im = placeholder(w, h, p["id"])
        if "poly" in p:
            mask = Image.new("L", (w, h), 0)
            ImageDraw.Draw(mask).polygon([(q[0] - x, q[1] - y) for q in p["poly"]], fill=255)
            page.paste(im, (x, y), mask)
            if p.get("border", True):
                pts = [tuple(q) for q in p["poly"]]
                d.line(pts + [pts[0]], fill=INK, width=BORDER, joint="curve")
        else:
            page.paste(im, (x, y))
            if p.get("border", True):
                d.rectangle((x - BORDER // 2, y - BORDER // 2, x + w + BORDER // 2, y + h + BORDER // 2), outline=INK, width=BORDER)
    # 文字层最后画，允许气泡压过格线（漫画常用）
    for p in spec["panels"]:
        x, y, w, h = p["rect"]
        bounds = (max(x, 0), max(y, 0), min(x + w, W), min(y + h, H))
        for it in p.get("items", []):
            if it["type"] == "sfx":
                sfx(page, it, x, y)
            elif it["type"] == "caption":
                caption(page, it, x, y, bounds)
            else:
                bubble(page, it, x, y, it["type"], bounds)
    if spec.get("label"):
        ImageDraw.Draw(page).text((W - 40, H - 24), spec["label"], font=font(22), fill=(120, 100, 80), anchor="rb")
    out = a.out or os.path.join(base, spec.get("out", "page.jpg"))
    page.convert("RGB").save(out, quality=93)
    print(f"已出页面 {out}，用到真图 {len(used)} 张：{', '.join(used) or '无'}")


if __name__ == "__main__":
    main()

"""人体结构复查用的拼图：把一章（或几章）所有格子按 3x2 拼成一张张大图，每格标"chNN 第P页 id"。
用法：在放 chNN/ 文件夹的目录下运行 python3 <技能目录>/scripts/anatomy_sheet.py 1 2 3 ... [-o anatomy_sheets]
复用格（panel 里有 image 字段）按 chNN/pages 相对路径找图；flip 的格子先翻转再贴，和成品一致。"""
import json, os, sys, argparse
from PIL import Image, ImageDraw, ImageFont, ImageOps

ap = argparse.ArgumentParser(); ap.add_argument("chapters", nargs="+", type=int); ap.add_argument("-o", default="anatomy_sheets")
a = ap.parse_args(); os.makedirs(a.o, exist_ok=True)
items = []
for c in a.chapters:
    ch = json.load(open(f"ch{c:02d}/chapter.json", encoding="utf-8"))
    for pi, page in enumerate(ch["pages"], 1):
        for p in page["panels"]:
            path = os.path.normpath(os.path.join(f"ch{c:02d}/pages", p["image"])) if p.get("image") else f"ch{c:02d}/img/{p['id']}.png"
            if os.path.exists(path):
                items.append({"label": f"ch{c:02d} 第{pi}页 {p['id']}", "path": path, "flip": p.get("flip", False)})
font = None
for f in [os.environ.get("COMIC_FONT", ""), "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
          "C:/Windows/Fonts/msyhbd.ttc", "/System/Library/Fonts/PingFang.ttc"]:
    if f and os.path.exists(f): font = ImageFont.truetype(f, 26); break
W, H = 596, 580
for g in range(0, len(items), 6):
    sheet = Image.new("RGB", (W * 3, (H + 40) * 2), "white"); d = ImageDraw.Draw(sheet)
    for k, it in enumerate(items[g:g + 6]):
        im = Image.open(it["path"]).convert("RGB")
        if it["flip"]: im = ImageOps.mirror(im)
        im.thumbnail((W, H)); x, y = (k % 3) * W, (k // 3) * (H + 40)
        sheet.paste(im, (x, y + 36)); d.text((x + 4, y + 2), it["label"], fill=(220, 0, 0), font=font)
    sheet.save(f"{a.o}/g{g // 6:02d}.jpg", quality=85)
json.dump(items, open(f"{a.o}/items.json", "w"), ensure_ascii=False, indent=1)
print(len(items), "格 →", (len(items) + 5) // 6, "张拼图在", a.o)

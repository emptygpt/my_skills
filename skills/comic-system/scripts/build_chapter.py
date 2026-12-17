#!/usr/bin/env python3
"""一章漫画的生产单：chapter.json → 每格完整提示词（prompts.md / prompts.json）+ 每页排版（pNN.json）。

用法：python3 build_chapter.py ch01/chapter.json [--chars characters.yaml]
（--chars 不写时，用 chapter.json 同一文件夹或上一层的 characters.yaml）

chapter.json:
{
  "chapter": 1, "title": "一斤一分银",
  "pages": [
    {"template": "T5", "panels": [
       {"id": "p01a", "cast": ["chenpi"], "prompt": "英文画面描述（不含画风和角色外貌）",
        "image": "可选，复用已有图片的路径（相对 chapter.json）", "flip": false, "focus": [0.5, 0.5],
        "items": [compose_page.py 的 items，坐标相对格子]}
    ]}
  ]
}
cast 里的角色，外貌锚定短语自动拼进提示词，保证每格长相一致。
模板（1600x2400 竖页，动感破格）：T5 = 顶部斜横格 + 中间出血大格 + 底部三竖格；
T4 = 顶部斜横格 + 中间两斜切竖格 + 底部出血大格；T5b = 顶部斜横格 + 中间三竖格 + 底部出血大格。
"""
import argparse, json, os
import yaml

STYLE = ("single comic panel artwork, Chinese semi-realistic manhua, clean confident ink-and-pencil linework with "
         "varied line weight, thin watercolor washes on cream rice paper, strong value separation between figures "
         "and background, readable silhouettes, clear local colors (not muddy), one dominant accent color per panel, "
         "dramatic camera angle, expressive acting, cinematic lighting, one single moment in one single frame (not a strip)")
NEG = ("text, letters, speech bubbles, panel borders, watermark, 3d render, cgi, plastic skin, anime big eyes, neon, "
       "oversaturated, heavy muddy painting, extra fingers, deformed hands, Qing dynasty queue, modern clothing, pretty-boy idol face for villains")

# 人体结构：GPT Image 不吃负向词，所以写成正向句子，每格都加（2026-12-17 人体复查教训）
ANATOMY = ("anatomically correct human bodies: every person has exactly two arms and two legs, "
           "five fingers of normal length on each hand (unless a character card says otherwise), "
           "every limb clearly attached to its own shoulder or hip, knees and elbows bend the natural way, "
           "the pelvis connects torso and legs; when two people touch, show only the hands that belong to them")

# 每个模板：格子几何 + 出图比例
TEMPLATES = {
    "T5": [
        {"poly": [[48, 48], [1552, 48], [1552, 520], [48, 640]], "ratio": "16:9"},
        {"poly": [[0, 668], [1600, 548], [1600, 1500], [0, 1620]], "border": False, "ratio": "16:9"},
        {"rect": [48, 1650, 482, 702], "ratio": "3:4"},
        {"rect": [558, 1650, 482, 702], "ratio": "3:4"},
        {"rect": [1068, 1650, 484, 702], "ratio": "3:4"},
    ],
    "T4": [
        {"poly": [[48, 48], [1552, 48], [1552, 600], [48, 720]], "ratio": "16:9"},
        {"poly": [[48, 748], [800, 748], [710, 1500], [48, 1500]], "ratio": "3:4"},
        {"poly": [[828, 748], [1552, 748], [1552, 1500], [738, 1500]], "ratio": "3:4"},
        {"poly": [[0, 1528], [1600, 1528], [1600, 2400], [0, 2400]], "border": False, "ratio": "16:9"},
    ],
    "T5b": [
        {"poly": [[48, 48], [1552, 48], [1552, 520], [48, 620]], "ratio": "16:9"},
        {"rect": [48, 648, 482, 680], "ratio": "3:4"},
        {"rect": [558, 648, 482, 680], "ratio": "3:4"},
        {"rect": [1068, 648, 484, 680], "ratio": "3:4"},
        {"poly": [[0, 1356], [1600, 1356], [1600, 2400], [0, 2400]], "border": False, "ratio": "16:9"},
    ],
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chapter")
    ap.add_argument("--chars", default=None)
    a = ap.parse_args()
    ch = json.load(open(a.chapter, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(a.chapter))
    if not a.chars:
        cands = [os.path.join(base, "characters.yaml"), os.path.join(base, "..", "characters.yaml")]
        a.chars = next((c for c in cands if os.path.exists(c)), cands[0])
    cast = yaml.safe_load(open(a.chars, encoding="utf-8"))["characters"]
    todo, md = [], [f"# 第{ch['chapter']}章《{ch['title']}》出图单", "",
                    "每格提示词已含画风和角色外貌，整段复制即可。负向词每格相同：", "", "```", NEG, "```", ""]
    for pi, page in enumerate(ch["pages"], 1):
        tpl = TEMPLATES[page["template"]]
        assert len(tpl) == len(page["panels"]), f"第{pi}页格数和模板 {page['template']} 不符"
        spec = {"size": [1600, 2400], "paper": "#F3EAD8", "out": f"page{pi:02d}.jpg",
                "label": f"第{ch['chapter']}章 · {pi} · 本页含AI生成内容", "panels": []}
        for geo, p in zip(tpl, page["panels"]):
            img = p.get("image") or f"img/{p['id']}.png"
            panel = {k: v for k, v in geo.items() if k != "ratio"}
            panel.update({"id": p["id"], "image": os.path.join("..", img) if not p.get("image") else img,
                          "focus": p.get("focus", [0.5, 0.5]), "items": p.get("items", [])})
            if p.get("flip"):
                panel["flip"] = True
            spec["panels"].append(panel)
            if p.get("image"):
                continue  # 复用旧图，不出新图
            looks = [cast[c]["anchor_en"] for c in p.get("cast", [])]
            full = ", ".join([STYLE, p["prompt"]] + looks + [ANATOMY, "no text"]) + f", {geo['ratio']}"
            todo.append({"id": p["id"], "ratio": geo["ratio"], "file": img, "prompt": full})
            md += [f"## {p['id']}（{geo['ratio']}）→ {img}", "", "```", full, "```", ""]
        os.makedirs(os.path.join(base, "pages"), exist_ok=True)
        json.dump(spec, open(os.path.join(base, "pages", f"p{pi:02d}.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    open(os.path.join(base, "prompts.md"), "w", encoding="utf-8").write("\n".join(md))
    json.dump(todo, open(os.path.join(base, "prompts.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"第{ch['chapter']}章：{len(ch['pages'])} 页，新出图 {len(todo)} 张 → prompts.md；排版 → pages/pNN.json")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""把分镜 storyboard.json + 角色卡 characters.yaml 拼成每一格的生图提示词。

用法:
  python3 build_prompts.py storyboard.json [--style ../style/style-guide.md] [--out prompts]
输出:
  <out>.json  机器用（每格 zh/en 正向、负向、参考图、种子）
  <out>.md    人看的，可直接复制到即梦 / 可灵 / 豆包 / Flux / SDXL

拼接顺序固定（顺序本身就是一致性的一部分，别改）:
  画风前缀 → 镜头 → 场景锚定 → 角色锚定（原样） → 动作 → 情绪 → 色彩强调 → 画幅
"""
import argparse, json, os, re, sys
import yaml

STYLE_ZH = ("国风写实插画，铅笔线稿加淡彩水彩，泛黄宣纸质感，低饱和暖褐色调，米黄色调为主，"
            "柔和漫射光，细腻线条可见，人物写实比例，空气透视，远景淡化成水彩晕染，电影感构图，"
            "线条为主色彩为辅，淡彩薄薄罩一层，大面积米白纸底留白，画面边缘和远景淡出成空白纸面")
STYLE_EN = ("Chinese ink-and-watercolor illustration, visible fine pencil linework, aged rice paper texture, "
            "muted warm sepia palette, beige and earth brown, low saturation, soft diffuse light, "
            "semi-realistic proportions, atmospheric perspective, distant crowd as watercolor wash, cinematic composition, "
            "line-led with only thin translucent washes, large areas of bare cream paper left unpainted, "
            "edges and far background fade out into blank paper")
NEG_ZH = "3D渲染，CG，塑料感皮肤，日漫大眼，赛璐珞平涂，粗黑描边，霓虹，过饱和，发光特效，镜头光晕，文字，水印，多余手指，畸形手，现代服装，清朝辫子，长辫子，满幅厚涂，油画质感，暗沉浑浊"
# FLUX schnell / 部分模型不吃负向提示词，用这句正向替代
POS_GUARD_EN = "realistic Chinese faces with natural eye size, hand-drawn look, no text"
NEG_EN = ("3d render, cgi, plastic skin, anime big eyes, cel shading, thick black outlines, neon, oversaturated, "
          "glowing effects, lens flare, text, watermark, extra fingers, deformed hands, modern clothing, "
          "Qing dynasty queue, long braids, heavy full-coverage painting, oil painting texture, muddy dark tones")

SHOT = {  # 镜头 → (中文, 英文)
    "远景": ("远景，大全景", "extreme wide establishing shot"),
    "全景": ("全景", "wide shot, full body"),
    "中景": ("中景，人物膝盖以上", "medium shot"),
    "中景仰拍": ("中景，低角度仰拍", "medium shot, low angle looking up"),
    "近景": ("近景，胸口以上", "medium close-up"),
    "过肩近景": ("过肩镜头，前景人物侧脸虚化，焦点在对面人物脸上", "over-the-shoulder close-up, blurred foreground profile"),
    "特写": ("特写", "close-up"),
    "大特写": ("大特写，微距", "extreme close-up, macro detail"),
}
ASPECT = {"video_16x9": ("16:9横版", "16:9", "1920x1080"), "strip_vertical": ("竖版条漫", "9:16", "1080x1920")}
MAX_FULL_ANCHORS = 2
CLOSE_SHOTS = {"特写", "大特写"}   # 一格里超过 2 个角色时，模型很难同时守住所有特征


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f) if path.endswith(".json") else yaml.safe_load(f)


def build(sb, cast, base_dir):
    chars, settings = cast.get("characters", {}), cast.get("settings", {})
    asp_zh, asp_en, size = ASPECT.get(sb.get("format", "video_16x9"), ASPECT["video_16x9"])
    out, warnings = [], []
    for p in sb["panels"]:
        pid = p["id"]
        shot_zh, shot_en = SHOT.get(p.get("shot", ""), (p.get("shot", ""), p.get("shot", "")))
        st = settings.get(p.get("setting"), {})
        zh = [STYLE_ZH, shot_zh]
        en = [STYLE_EN, shot_en]
        close = p.get("shot") in CLOSE_SHOTS
        if st:  # 特写镜头只用短场景描述，避免「几千个孩子排队」挤进手部特写
            zh.append(st.get("short_zh", st["anchor_zh"]) if close else st["anchor_zh"])
            en.append(st.get("short_en", st["anchor_en"]) if close else st["anchor_en"])
        refs, seeds = [], []
        ids = p.get("characters", [])
        if len(ids) > MAX_FULL_ANCHORS:
            warnings.append(f"{pid}: 一格里有 {len(ids)} 个角色，建议拆格或让次要角色虚化/背影")
        for cid in ids:
            c = chars.get(cid)
            if not c:
                warnings.append(f"{pid}: 角色 {cid} 不在角色卡里"); continue
            if p.get("detail") == "hands" and c.get("hands_zh"):
                # 手部特写：只写手和袖子，脸部特征写了反而让模型硬塞一张脸进画面
                zh.append(f"【{c['name']}的手】{c['hands_zh']}"); en.append(c["hands_en"])
            elif cid in (p.get("background_characters") or []):
                # 背景角色只取锚定短语前两段（身形+最醒目特征），既认得出又不抢主角
                zh.append(f"背景虚焦处的{c['name']}：" + "，".join(c["anchor_zh"].split("，")[:2]))
                en.append("out-of-focus figure in the background: " + ",".join(c["anchor_en"].split(",")[:2]))
            else:
                zh.append(f"【{c['name']}】{c['anchor_zh']}")
                en.append(c["anchor_en"])
            refs += c.get("ref_images") or []
            if c.get("seed") is not None:
                seeds.append(c["seed"])
            if not c.get("ref_images"):
                warnings.append(f"{pid}: 角色 {c['name']} 还没有定稿参考图，生成前先做三视图（见 references/characters.md）")
        zh.append(p["action"]); en.append(p.get("action_en") or ("ACTION (translate): " + p["action"]))
        if p.get("mood"):
            zh.append(f"氛围{p['mood']}")
        if p.get("color_accent"):
            zh.append(f"色彩点缀：{p['color_accent']}，其余保持低饱和")
            en.append("small color accent only, rest stays desaturated")
        if p.get("ui_overlay"):
            zh.append("画面中央留出空白区域用于后期叠加数值牌，不要画任何文字")
            en.append("leave clean empty space in the center for a later overlay, no text")
        zh.append(asp_zh); en.append(POS_GUARD_EN); en.append(asp_en)
        out.append({
            "id": pid, "beat": p.get("beat"), "size": size,
            "prompt_zh": "，".join(x.strip("，, ") for x in zh if x),
            "prompt_en": ", ".join(x.strip("，, ") for x in en if x),
            "negative_zh": NEG_ZH, "negative_en": NEG_EN,
            "ref_images": sorted(set(refs)), "seed": seeds[0] if seeds else None,
            "characters": ids,
        })
    # 去重警告（同一角色缺参考图只提示一次）
    seen, uniq = set(), []
    for w in warnings:
        key = re.sub(r"^P\d+: ", "", w)
        if key not in seen:
            seen.add(key); uniq.append(w)
    return out, uniq


def to_md(sb, items, warnings):
    lines = [f"# 生图提示词：{sb.get('title','')} {sb.get('episode','')}", "",
             "每格先用中文提示词（即梦/可灵/豆包），英文给 Flux/SDXL/Midjourney。负向提示词每格相同。", ""]
    if warnings:
        lines += ["## 生成前要处理的提醒", ""] + [f"- {w}" for w in warnings] + [""]
    lines += ["## 通用负向提示词", "", "```", NEG_ZH, "```", "", "```", NEG_EN, "```", ""]
    for it in items:
        lines += [f"## {it['id']}（{it['beat']}，{it['size']}）", "", "中文：", "```", it["prompt_zh"], "```",
                  "English:", "```", it["prompt_en"], "```"]
        if it["ref_images"]:
            lines.append("参考图：" + "、".join(it["ref_images"]))
        lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("storyboard")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    sb = load(a.storyboard)
    base = os.path.dirname(os.path.abspath(a.storyboard))
    cast = load(os.path.join(base, sb.get("characters_file", "characters.yaml")))
    items, warnings = build(sb, cast, base)
    out = a.out or os.path.join(base, "prompts")
    with open(out + ".json", "w", encoding="utf-8") as f:
        json.dump({"panels": items, "warnings": warnings}, f, ensure_ascii=False, indent=2)
    with open(out + ".md", "w", encoding="utf-8") as f:
        f.write(to_md(sb, items, warnings))
    print(f"写出 {len(items)} 格提示词 → {out}.json / {out}.md")
    for w in warnings:
        print("提醒:", w)


if __name__ == "__main__":
    sys.exit(main())

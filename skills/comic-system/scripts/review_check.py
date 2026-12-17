#!/usr/bin/env python3
"""评审的「机器能查的那一半」。人眼/视觉模型那一半（脸像不像、痣在不在）见 references/review.md。

用法:
  python3 review_check.py storyboard.json [--prompts prompts.json] [--panels panels/] [--out review_auto]
  python3 review_check.py --images 某个文件夹     # 只查图片画风（例：拿参考截帧校准）

查四类，每类 0–100 分，再按权重合成总分：
  风格匹配 30%   图片：16:9、分辨率、平均饱和度/明度落在画风区间、暖色调、无纯黑大块
  角色一致 30%   文本：每格提示词是否原样包含角色锚定短语、单格锚定数、参考图/种子是否填了
  叙事清晰 25%   分镜：字段齐全、开场有远景/全景、景别不单调、字幕每行≤14字、每格时长 2–8 秒
  平台合规 15%   有没有 AI 标注、来源/版权说明、负向词里禁文字水印
任何一条「红线」（缺图、锚定短语丢失、字幕超长、没 AI 标注）都会进「重做清单」。
"""
import argparse, colorsys, glob, json, os, sys
import yaml
from PIL import Image

# 画风区间：从参考画风的 6 张截帧量出来的（见 references/style-guide.md 第 2 节），两边各放宽一点；换画风时改这里
SAT_RANGE = (0.10, 0.38)
VAL_RANGE = (0.40, 0.88)
WARM_HUE = (15, 55)            # 平均色相（度），米黄~暖褐
MIN_PAPER = 0.15               # 米白纸底（亮且灰）占比下限；参考帧白天戏实测 18%–79%，夜戏除外；低于 25% 时目测再看一遍
MIN_W, MIN_H = 1280, 720
MAX_SUB = 14
DUR_RANGE = (2, 8)
REQUIRED = ["id", "shot", "characters", "action", "subtitle", "duration_s"]
WIDE = {"远景", "全景"}
WEIGHTS = {"风格匹配": 0.30, "角色一致": 0.30, "叙事清晰": 0.25, "平台合规": 0.15}


def image_stats(path):
    im = Image.open(path).convert("RGB")
    w, h = im.size
    small = im.resize((160, 90))
    px = [tuple(int(v) for v in row) for row in __import__('numpy').asarray(small).reshape(-1, 3)]
    hs = [colorsys.rgb_to_hsv(r / 255, g / 255, b / 255) for r, g, b in px]
    sat = sum(x[1] for x in hs) / len(hs)
    val = sum(x[2] for x in hs) / len(hs)
    r, g, b = (sum(c[i] for c in px) / len(px) for i in range(3))
    hue = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)[0] * 360
    black = sum(1 for x in hs if x[2] < 0.12) / len(hs)
    paper = sum(1 for x in hs if x[2] > 0.78 and x[1] < 0.25) / len(hs)
    return {"w": w, "h": h, "aspect": round(w / h, 3), "sat": round(sat, 3), "val": round(val, 3),
            "hue": round(hue, 1), "black_ratio": round(black, 3), "paper_ratio": round(paper, 3)}


def check_image(path, aspect=16 / 9):
    s = image_stats(path)
    issues = []
    if abs(s["aspect"] - aspect) / aspect > 0.02:
        issues.append(("红", f"画幅 {s['w']}x{s['h']} 不是 16:9"))
    if s["w"] < MIN_W or s["h"] < MIN_H:
        issues.append(("黄", f"分辨率 {s['w']}x{s['h']} 偏低，成片会糊"))
    if not SAT_RANGE[0] <= s["sat"] <= SAT_RANGE[1]:
        issues.append(("红", f"平均饱和度 {s['sat']} 超出画风区间 {SAT_RANGE}（太艳或太灰）"))
    if not VAL_RANGE[0] <= s["val"] <= VAL_RANGE[1]:
        issues.append(("黄", f"平均明度 {s['val']} 超出 {VAL_RANGE}（太暗或过曝）"))
    if not WARM_HUE[0] <= s["hue"] <= WARM_HUE[1]:
        issues.append(("红", f"整体色相 {s['hue']}° 不在暖褐米黄区间 {WARM_HUE}"))
    if s["black_ratio"] > 0.15:
        issues.append(("黄", f"近黑像素占 {s['black_ratio']:.0%}，画风是淡彩，不该有大块死黑"))
    if s["paper_ratio"] < MIN_PAPER and s["val"] > 0.5:
        issues.append(("黄", f"米白纸底只占 {s['paper_ratio']:.0%}，满幅厚涂，参考画风要大面积留白"))
    score = 100 - 30 * sum(1 for l, _ in issues if l == "红") - 10 * sum(1 for l, _ in issues if l == "黄")
    return max(score, 0), s, issues


def find_panel(d, pid):
    for ext in ("png", "jpg", "jpeg", "webp"):
        p = os.path.join(d, f"{pid}.{ext}")
        if os.path.exists(p):
            return p
    return None


def review(sb, cast, prompts, panel_dir, has_ai_label):
    chars = cast.get("characters", {})
    pmap = {p["id"]: p for p in (prompts or {}).get("panels", [])}
    res = {k: [] for k in WEIGHTS}  # 每类：(panel, 等级, 说明)
    per_panel_style, image_info, missing = [], {}, []
    shots = [p.get("shot") for p in sb["panels"]]
    if shots and shots[0] not in WIDE:
        res["叙事清晰"].append(("全片", "黄", "第一格不是远景/全景，观众不知道在哪"))
    for i in range(len(shots) - 2):
        if shots[i] == shots[i + 1] == shots[i + 2]:
            res["叙事清晰"].append((sb["panels"][i]["id"], "黄", f"连续三格都是「{shots[i]}」，节奏发闷"))
    total = 0
    for p in sb["panels"]:
        pid = p.get("id", "?")
        for k in REQUIRED:
            if k not in p or p[k] in (None, "", []):
                res["叙事清晰"].append((pid, "红", f"缺字段 {k}"))
        for s in p.get("subtitle", []):
            if len(s.replace(" ", "")) > MAX_SUB:
                res["叙事清晰"].append((pid, "红", f"字幕「{s}」{len(s.replace(' ', ''))} 字，超过 {MAX_SUB} 字，手机上会换行或看不完"))
        d = p.get("duration_s", 0)
        total += d
        if not DUR_RANGE[0] <= d <= DUR_RANGE[1]:
            res["叙事清晰"].append((pid, "黄", f"时长 {d}s 不在 {DUR_RANGE}"))
        if d and p.get("subtitle") and sum(len(s) for s in p["subtitle"]) / d > 6:
            res["叙事清晰"].append((pid, "黄", "字幕字数/秒 > 6，读不完"))
        # 角色一致：锚定短语有没有原样进提示词
        pr = pmap.get(pid)
        full = [c for c in p.get("characters", [])]
        if len(full) > 2:
            res["角色一致"].append((pid, "黄", f"一格里 {len(full)} 个完整角色，模型守不住特征，建议拆格"))
        for c in dict.fromkeys(full + p.get("background_characters", [])):
            if c not in chars:
                res["角色一致"].append((pid, "红", f"角色 {c} 不在角色卡里"))
                continue
            if pr is None:
                continue
            ch = chars[c]
            want = ch.get("hands_en") if p.get("detail") == "hands" and ch.get("hands_en") else ch["anchor_en"]
            bg = c in p.get("background_characters", [])
            if bg:  # 背景角色只要求前两段锚定
                want = ",".join(ch["anchor_en"].split(",")[:2])
            if want not in pr.get("prompt_en", ""):
                res["角色一致"].append((pid, "红", f"英文提示词里 {ch['name']} 的锚定短语被改动或丢了"))
            want_zh = "，".join(ch["anchor_zh"].split("，")[:2]) if bg else ch["anchor_zh"]
            if p.get("detail") != "hands" and want_zh not in pr.get("prompt_zh", ""):
                res["角色一致"].append((pid, "红", f"中文提示词里 {ch['name']} 的锚定短语被改动或丢了"))
        if pr is None and prompts is not None:
            res["角色一致"].append((pid, "红", "没有生成这一格的提示词"))
        # 图片
        img = find_panel(panel_dir, pid) if panel_dir else None
        if img is None:
            missing.append(pid)
            res["风格匹配"].append((pid, "红", "还没有出图（成片里是分镜占位）"))
        else:
            sc, st, iss = check_image(img)
            per_panel_style.append(sc)
            image_info[pid] = st
            for lvl, msg in iss:
                res["风格匹配"].append((pid, lvl, msg))
    used = {c for p in sb["panels"] for c in p.get("characters", [])}
    for c in sorted(used):
        if c in chars and not chars[c].get("ref_images"):
            res["角色一致"].append((chars[c]["name"], "黄", "没有定稿参考图（三视图），跨格只能靠文字锚定，脸会漂"))
        if c in chars and chars[c].get("seed") is None:
            res["角色一致"].append((chars[c]["name"], "黄", "没有记录种子"))
    # 平台合规
    if not has_ai_label:
        res["平台合规"].append(("全片", "红", "画面/简介没有 AI 生成标注（B站、抖音都要求）"))
    if not sb.get("source"):
        res["平台合规"].append(("全片", "红", "分镜没写原著来源"))
    res["平台合规"].append(("全片", "黄", "改编授权：发布前确认你有这本小说的改编权（作者本人或已获授权）"))
    if prompts and not all("文字" in p.get("negative_zh", "") for p in prompts.get("panels", [])):
        res["平台合规"].append(("全片", "黄", "负向词没排除文字/水印，画面里可能出现乱码字"))

    def score(items, base=100):
        return max(0, base - 25 * sum(1 for _, l, _ in items if l == "红") - 5 * sum(1 for _, l, _ in items if l == "黄"))
    scores = {k: score(v) for k, v in res.items()}
    if per_panel_style:  # 有图时风格分用图片平均分再扣缺图
        scores["风格匹配"] = max(0, round(sum(per_panel_style) / len(sb["panels"])))
    total_score = round(sum(scores[k] * w for k, w in WEIGHTS.items()))
    redo = sorted({(pid, msg) for k, v in res.items() for pid, lvl, msg in v if lvl == "红"})
    return {"scores": scores, "total": total_score, "passed": total_score >= 80 and not redo,
            "duration_total_s": total, "missing_images": missing, "image_stats": image_info,
            "findings": {k: [{"where": a, "level": b, "note": c} for a, b, c in v] for k, v in res.items()},
            "redo": [{"where": a, "note": b} for a, b in redo]}


def to_md(r, title):
    L = [f"# 自动评审：{title}", "", f"总分 **{r['total']}** / 100，{'通过' if r['passed'] else '未通过'}（≥80 且没有红线才算过）",
         f"全片时长 {r['duration_total_s']} 秒", "", "| 维度 | 权重 | 得分 |", "|---|---|---|"]
    L += [f"| {k} | {int(WEIGHTS[k]*100)}% | {r['scores'][k]} |" for k in WEIGHTS]
    L += ["", "## 重做清单（红线）", ""]
    L += [f"- **{x['where']}**：{x['note']}" for x in r["redo"]] or ["- 无"]
    L += ["", "## 全部发现", ""]
    for k, v in r["findings"].items():
        L.append(f"### {k}")
        L += [f"- [{x['level']}] {x['where']}：{x['note']}" for x in v] or ["- 没发现问题"]
        L.append("")
    if r["image_stats"]:
        L += ["## 图片数据", "", "| 格 | 尺寸 | 饱和度 | 明度 | 色相 |", "|---|---|---|---|---|"]
        L += [f"| {k} | {s['w']}x{s['h']} | {s['sat']} | {s['val']} | {s['hue']}° |" for k, s in r["image_stats"].items()]
    L += ["", "> 机器只查得了一半。角色脸、痣、发髻、道具、动作对不对，要按 references/review.md 逐格看图。"]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("storyboard", nargs="?")
    ap.add_argument("--prompts")
    ap.add_argument("--panels")
    ap.add_argument("--compose-log", help="compose.py 的 compose_log.json；没传 --no-ai-label 就算有 AI 标注")
    ap.add_argument("--no-ai-label", action="store_true")
    ap.add_argument("--images", help="只查这个文件夹里所有图片的画风")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.images:
        bad = 0
        for f in sorted(glob.glob(os.path.join(a.images, "*"))):
            if not f.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                continue
            sc, s, iss = check_image(f)
            # 参考截帧本身是视频播放器裁出来的，画幅不一定严格 16:9，校准时只看颜色
            iss = [x for x in iss if "画幅" not in x[1] and "分辨率" not in x[1]]
            ok = not any(l == "红" for l, _ in iss)
            bad += not ok
            print(f"{'通过' if ok else '不通过'}  {os.path.basename(f)}  饱和度{s['sat']} 明度{s['val']} 色相{s['hue']}°  " +
                  "；".join(m for _, m in iss))
        sys.exit(1 if bad else 0)
    base = os.path.dirname(os.path.abspath(a.storyboard))
    sb = json.load(open(a.storyboard, encoding="utf-8"))
    cast = yaml.safe_load(open(os.path.join(base, sb.get("characters_file", "characters.yaml")), encoding="utf-8"))
    pp = a.prompts or os.path.join(base, "prompts.json")
    prompts = json.load(open(pp, encoding="utf-8")) if os.path.exists(pp) else None
    panel_dir = a.panels or os.path.join(base, "panels")
    r = review(sb, cast, prompts, panel_dir, has_ai_label=not a.no_ai_label)
    out = a.out or os.path.join(base, "review_auto")
    json.dump(r, open(out + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(out + ".md", "w", encoding="utf-8").write(to_md(r, sb.get("title", "")))
    print(f"总分 {r['total']}，{'通过' if r['passed'] else '未通过'}，重做 {len(r['redo'])} 项 → {out}.md")


if __name__ == "__main__":
    main()

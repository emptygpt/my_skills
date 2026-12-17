#!/usr/bin/env python3
"""用 OpenAI 兼容的生图接口，按 prompts.json 批量出图。

只用 Python 自带库。key 和接口地址只从环境变量读，脚本不保存、不打印它们。

两种 prompts.json 都认：
  - build_prompts.py 出的（{"panels": [{"id": "P01", "prompt_en": ...}]}）→ 存成 <out>/P01.png
  - build_chapter.py 出的（[{"id": "p01a", "ratio": "16:9", "file": "img/p01a.png", "prompt": ...}]）
    → 存到 prompts.json 旁边的 file 路径，尺寸按 ratio 选

用法：
  macOS / Linux:
    export IMG_API_KEY="你的key"
    export IMG_BASE_URL="接口地址，例如 https://example.com/v1"
    python3 scripts/gen_images.py <集目录>/prompts.json

  Windows PowerShell:
    $env:IMG_API_KEY="你的key"
    $env:IMG_BASE_URL="接口地址"
    python scripts/gen_images.py <集目录>/prompts.json

可选参数：
  --out panels            图存哪（默认 prompts.json 旁边的 panels/；章节格式用各格自己的 file）
  --model gpt-image-1     模型名（按你的接口改，例如 dall-e-3）
  --size 1536x1024        尺寸（不写时：章节格式按 ratio 选，其余 1536x1024）
  --lang en|zh            用英文还是中文提示词（默认 en）
  --only P03,P07          只出这几格
  --n 1                   每格出几张（多张存成 P01_2.png 这样）
  --force                 已有的图也重新出

注意：有些站点超时也照样扣费。超时后先去站点的生成记录里找图，找不到再用 --only 重出，别连着重试。
"""
import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

RATIO_SIZE = {"16:9": "1536x1024", "3:4": "1024x1536", "9:16": "1024x1536", "1:1": "1024x1024"}

NEG_EN = ("Avoid: 3d render, cgi, plastic skin, anime big eyes, cel shading, thick black outlines, "
          "neon, oversaturated, glowing effects, lens flare, text, watermark, extra fingers, "
          "deformed hands, modern clothing.")
NEG_ZH = ("避免：3D渲染，CG，塑料感皮肤，日漫大眼，赛璐珞平涂，粗黑描边，霓虹，过饱和，发光特效，"
          "镜头光晕，文字，水印，多余手指，畸形手，现代服装。")


def post(url, key, body, timeout=300):
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def fetch(url, timeout=120):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def load_jobs(path, out_dir, lang):
    """把两种 prompts.json 统一成 [(id, prompt, 目标文件, 比例)]。"""
    data = json.load(open(path, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(path))
    jobs = []
    if isinstance(data, dict):  # build_prompts.py 格式
        out_dir = out_dir or os.path.join(base, "panels")
        for p in data["panels"]:
            prompt = (p["prompt_en"] + "\n" + NEG_EN) if lang == "en" else (p["prompt_zh"] + "\n" + NEG_ZH)
            jobs.append((p["id"], prompt, os.path.join(out_dir, p["id"] + ".png"), "16:9"))
    else:  # build_chapter.py 格式：提示词已含画风和人体结构句，GPT Image 不看负向词
        for p in data:
            target = os.path.join(out_dir, os.path.basename(p["file"])) if out_dir else os.path.join(base, p["file"])
            jobs.append((p["id"], p["prompt"], target, p.get("ratio", "16:9")))
    return jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prompts", help="build_prompts.py 或 build_chapter.py 出的 prompts.json")
    ap.add_argument("--out", default=None)
    ap.add_argument("--model", default="gpt-image-1")
    ap.add_argument("--size", default=None)
    ap.add_argument("--lang", choices=["en", "zh"], default="en")
    ap.add_argument("--only", default="")
    ap.add_argument("--n", type=int, default=1)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    key = os.environ.get("IMG_API_KEY", "").strip()
    base = os.environ.get("IMG_BASE_URL", "").strip().rstrip("/")
    if not key or not base:
        sys.exit("请先设置环境变量 IMG_API_KEY 和 IMG_BASE_URL（见文件开头的用法）。")
    url = base + "/images/generations"

    only = {x.strip().lower() for x in a.only.split(",") if x.strip()}
    ok, fail = [], []
    for pid, prompt, target, ratio in load_jobs(a.prompts, a.out, a.lang):
        if only and pid.lower() not in only:
            continue
        os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
        if os.path.exists(target) and not a.force:
            print(f"{pid} 已存在，跳过（加 --force 重出）")
            continue
        size = a.size or RATIO_SIZE.get(ratio, "1536x1024")
        body = {"model": a.model, "prompt": prompt, "size": size, "n": a.n}
        print(f"{pid} 出图中…", flush=True)
        for attempt in range(3):
            try:
                res = post(url, key, body)
                items = res.get("data") or []
                if not items:
                    raise RuntimeError("接口没有返回图片：" + json.dumps(res, ensure_ascii=False)[:300])
                stem, ext = os.path.splitext(target)
                for i, it in enumerate(items):
                    if it.get("b64_json"):
                        data = base64.b64decode(it["b64_json"])
                    elif it.get("url"):
                        data = fetch(it["url"])
                    else:
                        raise RuntimeError("返回里既没有 b64_json 也没有 url")
                    name = target if i == 0 else f"{stem}_{i + 1}{ext}"
                    with open(name, "wb") as f:
                        f.write(data)
                print(f"{pid} 完成")
                ok.append(pid)
                break
            except urllib.error.HTTPError as e:
                msg = e.read().decode("utf-8", "replace")[:300]
                print(f"{pid} 第{attempt + 1}次失败：HTTP {e.code} {msg}")
                if e.code in (400, 401, 403, 404):
                    break  # 参数或 key 问题，重试没用
            except Exception as e:  # 网络超时等
                print(f"{pid} 第{attempt + 1}次失败：{e}")
                if "timed out" in str(e).lower():
                    print("  超时：先去站点生成记录里找图（超时也可能已扣费），别连着重试。")
                    break
            time.sleep(5 * (attempt + 1))
        if pid not in ok:
            fail.append(pid)

    print("\n完成：", ", ".join(ok) or "无")
    if fail:
        print("失败：", ", ".join(fail))
        print("提示：401/403 多半是 key 不对；404 多半是接口地址或模型名不对；"
              "400 尺寸不支持时试试 --size 1024x1024 或 --model dall-e-3 --size 1792x1024。")
        print("出错了就按 SKILL.md 的「出错后：更新技能」记一条：python3 scripts/lessons.py add ...")
        sys.exit(1)


if __name__ == "__main__":
    main()

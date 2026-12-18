#!/usr/bin/env python3
"""小说 → 漫画的交接工具：把书项目里的一章打包成 comic-system 能直接用的材料，并在出图前、发布前检查。

只读书项目，不改它；只写漫画目录。不花钱、不联网。

  python3 novel2comic.py scan   <书目录>
      认出书项目的结构，列出所有章节（章号、标题、字数、文件）。

  python3 novel2comic.py pack   <书目录> --chapter 3 --out <漫画目录> [--rights own] [--rating all-ages] [--accepted]
      把第 3 章（也可以 3-4，两章并成一话）打包到 <漫画目录>/ch03/：
        source.md     正文（改编时台词从这里取）
        card.json     章节卡（书里有就复制，没有就留一份待填的空卡）
        context.md    出场人物的外貌设定和当前状态、读者此时知道什么、金手指规则、细纲/合同、分级初筛
        handoff.json  来源文件和指纹、授权、目标分级
      并把新出场的人物以「待写锚定」的空卡加进 <漫画目录>/characters.yaml（已有的角色一个字不动）。
      重复打包只刷新上面四个文件；正文改过时留 source.prev.md 和 source.diff。chapter.json、图、页从不覆盖。

  python3 novel2comic.py check  <漫画目录> --chapter 3 [--stage draw|publish]
      draw（默认，出图前）：章节卡完整、分镜覆盖关键节拍、角色卡都写了锚定、气泡字数、正文没在打包后改过、分级初筛。
      publish（发布前）：再加授权必须明确、分级风险必须清零。有 ✗ 时退出码 1。

  python3 novel2comic.py status <漫画目录>
      每一话走到哪一步：打包、章节卡、分镜、提示词、图、页、正文是否过期。

参数：
  --rights   own（自己的书）| licensed（有改编授权）| unknown（默认，发布前必须改）
  --rating   all-ages（默认，最严）| teen | mature   目标平台分级
  --accepted 这一章已经通过小说那边的验收（空白读者冷读或作者点头）
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
SCHEMA = "novel-to-comic/handoff@1"
SKIP_DIRS = {"原稿", "原文", "对标", "拆文库", "拆书", "修改库", "大纲", "设定", "追踪", "扩展", "交接", "node_modules", "草稿", "old", "backup"}
CH_RE = re.compile(r"^第0*(\d+)章[_\-—\s·]*([^/\\]*?)\.(md|txt)$")
APPEARANCE_KEYS = ("外貌", "外形", "长相", "样貌", "相貌", "身材", "身高", "体型", "发", "眼", "脸", "疤", "痣",
                   "穿", "衣", "袍", "服", "肤", "胡", "年纪", "年龄", "岁", "标志", "特征")
CHANGE_KEYS = ("白头", "白发", "断", "瞎", "疤", "伤", "换上", "换了", "剃", "毁容", "残", "包扎", "绷带", "胖了", "瘦了")
ALIAS_RE = re.compile(r"(?:别名|外号|绰号|又名|又称|小名|称呼)[：:]\s*(.+)")

# ---------------------------------------------------------------- 分级初筛（关键词，只做提醒，不代替人工判断）
RATING_LEXICON = {
    "强烈脏话": ["他妈的", "妈的", "他娘的", "操你", "卧槽", "狗日", "王八蛋", "婊子", "杂种", "贱人", "滚你"],
    "血腥": ["断指", "剁下", "剁了", "砍断", "砍下", "斩首", "血肉模糊", "肠子", "内脏", "割喉", "挖眼", "断臂",
           "血流如注", "鲜血喷", "开膛", "指头"],
    "烟酒毒": ["烟斗", "抽烟", "吸烟", "旱烟", "烟袋", "吸毒", "毒品", "烟锅"],
    "自伤": ["自残", "割腕", "撞墙", "上吊", "自尽", "自杀", "咬舌"],
    "性": ["赤裸", "裸体", "宽衣解带", "床笫", "春宫"],
}
MINOR_WORDS = ["孩子", "小孩", "孩童", "男孩", "女孩", "少年", "少女", "童子", "小童", "娃", "幼"]
VIOLENCE_WORDS = ["毒打", "殴打", "踢", "踹", "掐住", "掐着", "鞭", "扇了", "耳光", "揍", "抽打", "砍", "刺进",
                  "按在地上", "打得", "拳打", "一脚"]
AGE_RE = re.compile(r"([0-9]{1,2}|[一二三四五六七八九十]{1,3})岁")
CN_NUM = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
# 各分级下：哪些类别算 ✗（必须处理），哪些算 ！（提醒）
RATING_POLICY = {
    "all-ages": {"fail": {"强烈脏话", "血腥", "烟酒毒", "自伤", "性", "成人伤害未成年"}, "warn": set()},
    "teen": {"fail": {"强烈脏话", "血腥", "自伤", "性", "成人伤害未成年"}, "warn": {"烟酒毒"}},
    "mature": {"fail": {"成人伤害未成年"}, "warn": {"自伤", "性", "血腥"}},
}


def _utf8() -> None:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def cn_age(tok: str) -> int:
    if tok.isdigit():
        return int(tok)
    if tok == "十":
        return 10
    if tok.startswith("十"):
        return 10 + CN_NUM.get(tok[1:], 0)
    if "十" in tok:
        a, _, b = tok.partition("十")
        return CN_NUM.get(a, 0) * 10 + CN_NUM.get(b, 0)
    return CN_NUM.get(tok, 0)


def chars_of(text: str) -> int:
    return len(re.sub(r"\s", "", text))


# ---------------------------------------------------------------- 书项目

def find_chapters(book: Path) -> list[dict]:
    """oh-story 长篇：正文/第NNN章_章名.md（可能分卷子目录）；也认 第一卷/新稿/第001章.md 这类手工目录；
    短篇：正文.md 当第 1 章。同一章号有多个文件时，优先 正文/ 目录、再取最新修改的。"""
    found: dict[int, list[Path]] = {}
    for root, dirs, files in os.walk(book):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS]
        for f in files:
            m = CH_RE.search(f)
            if m:
                found.setdefault(int(m.group(1)), []).append(Path(root) / f)
    out = []
    for no, paths in sorted(found.items()):
        paths.sort(key=lambda p: ("正文" not in p.parts, -p.stat().st_mtime))
        p = paths[0]
        m = CH_RE.search(p.name)
        title = (m.group(2) or "").strip()
        if not title:  # 标题可能写在正文第一行
            first = read(p).strip().splitlines()[:1]
            t = re.sub(r"^#+\s*", "", first[0]) if first else ""
            title = re.sub(r"^第0*\d+章[\s·_\-—:：]*", "", t).strip()
        out.append({"no": no, "title": title, "path": p, "others": paths[1:]})
    if not out and (book / "正文.md").exists():
        out.append({"no": 1, "title": "", "path": book / "正文.md", "others": []})
    return out


def parse_range(s: str) -> list[int]:
    if "-" in s:
        a, b = s.split("-", 1)
        return list(range(int(a), int(b) + 1))
    return [int(s)]


def character_files(book: Path) -> dict[str, Path]:
    out = {}
    for d in (book / "设定" / "角色", book / "设定" / "人物"):
        if d.is_dir():
            for f in sorted(d.rglob("*.md")):
                if f.stem not in ("README", "索引", "人物表", "角色表"):
                    out[f.stem] = f
    return out


def aliases_in(text: str) -> list[str]:
    al = []
    for m in ALIAS_RE.finditer(text):
        for a in re.split(r"[、，,/；;\s]+", m.group(1)):
            a = a.strip(" 「」“”\"'（）()")
            if 1 < len(a) <= 6:
                al.append(a)
    return al


def tracking_snapshots(book: Path) -> dict[str, str]:
    """oh-story 的 追踪/_tracking-state.json + 追踪/角色状态/<名>.md；也认手工的 追踪/人物状态.md（按名字找行）。"""
    snaps: dict[str, str] = {}
    st = book / "追踪" / "_tracking-state.json"
    if st.exists():
        try:
            data = json.loads(read(st))
            for name, v in (data.get("character_snapshots") or {}).items():
                snaps[name] = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        except json.JSONDecodeError:
            pass
    d = book / "追踪" / "角色状态"
    if d.is_dir():
        for f in d.glob("*.md"):
            snaps.setdefault(f.stem, read(f)[:600])
    return snaps


def manual_state_lines(book: Path, name: str) -> list[str]:
    out = []
    for f in (book / "追踪" / "人物状态.md", book / "连载档案" / "人物现状.md"):
        if f.exists():
            out += [ln.strip() for ln in read(f).splitlines() if name in ln][:4]
    return out


def appearance_excerpt(text: str, limit: int = 700) -> str:
    if chars_of(text) <= limit:
        return text.strip()
    keep = [ln.strip() for ln in text.splitlines() if ln.strip() and any(k in ln for k in APPEARANCE_KEYS)]
    s = "\n".join(keep)
    return (s[:limit] + "…") if len(s) > limit else s


def load_json(p: Path):
    try:
        return json.loads(read(p))
    except (OSError, json.JSONDecodeError):
        return None


def reader_knowledge(book: Path, at: int) -> tuple[list[str], list[str]]:
    know = load_json(book / "扩展" / "人物已知事实.json") or {}
    knows, hidden = [], []
    for f in know.get("facts", []):
        by = [k for k in f.get("known_by", []) if k.get("who") == "读者" and isinstance(k.get("since"), int)]
        line = f"{f.get('id', '')} {f.get('fact', '')}"
        if any(k["since"] <= at for k in by):
            knows.append(line)
        elif f.get("truth") in ("作者真相", "误导") and (f.get("since_chapter") or 0) <= at:
            hidden.append(line)
    return knows, hidden


def golden_finger(book: Path, chapters: list[int]) -> list[str]:
    led = load_json(book / "扩展" / "金手指账本.json")
    if not led:
        return []
    gf = led.get("golden_finger", {})
    out = [f"金手指：{gf.get('name', '')}"]
    out += [f"- {r.get('id', '')} {r.get('text', '')}" for r in gf.get("rules", []) if "待定" not in r.get("text", "")]
    used = [e for e in led.get("usage_log", []) if e.get("chapter") in chapters]
    for e in used:
        what = e.get("counter") or e.get("resource") or ("反馈" if e.get("feedback") else "")
        out.append(f"- 本章使用：{what} {e.get('delta', '')} {e.get('reason', '')}".rstrip())
    return out if len(out) > 1 else []


def find_card(book: Path, no: int) -> Path | None:
    for base in (book / "拆书", book / "拆文库"):
        if base.is_dir():
            hits = sorted(base.glob(f"*/cards/{no:04d}.json"))
            if hits:
                return hits[0]
    return None


def outline_files(book: Path, no: int) -> list[Path]:
    names = [f"细纲_第{no:03d}章.md", f"合同_第{no:03d}章.md", f"计谋_第{no:03d}章.md"]
    return [book / "大纲" / n for n in names if (book / "大纲" / n).exists()]


# ---------------------------------------------------------------- 分级初筛

def rating_scan(text: str) -> list[tuple[str, int, str]]:
    hits = []
    paras = [p for p in re.split(r"\n\s*\n|\n", text)]
    for i, para in enumerate(paras, 1):
        for cat, words in RATING_LEXICON.items():
            for w in words:
                j = para.find(w)
                if j >= 0:
                    hits.append((cat, i, para[max(0, j - 10): j + len(w) + 10].strip()))
                    break
        minor = any(w in para for w in MINOR_WORDS) or any(0 < cn_age(m.group(1)) < 18 for m in AGE_RE.finditer(para))
        if minor:
            for w in VIOLENCE_WORDS:
                j = para.find(w)
                if j >= 0:
                    hits.append(("成人伤害未成年", i, para[max(0, j - 12): j + len(w) + 12].strip()))
                    break
    return hits


def judge(hits, rating: str):
    pol = RATING_POLICY[rating]
    fails = [h for h in hits if h[0] in pol["fail"]]
    warns = [h for h in hits if h[0] in pol["warn"]]
    return fails, warns


# ---------------------------------------------------------------- characters.yaml

def need_yaml():
    if yaml is None:
        sys.exit("需要 PyYAML：pip install pyyaml")


def load_cast(comic: Path) -> dict:
    p = comic / "characters.yaml"
    if not p.exists():
        return {}
    need_yaml()
    return (yaml.safe_load(read(p)) or {}).get("characters") or {}


def cast_names(cast: dict) -> dict[str, str]:
    """名字 / 别名 → 角色 id"""
    m = {}
    for cid, c in cast.items():
        c = c or {}
        for n in [cid, c.get("name")] + list(c.get("aliases") or []):
            if n:
                m[str(n)] = cid
    return m


def yq(s: str) -> str:
    return json.dumps(s, ensure_ascii=False)


def stub_text(name: str, aliases: list[str], src: str, src_sha: str, chapter: int) -> str:
    al = ", ".join(yq(a) for a in aliases)
    return (f"  {yq(name)}:\n"
            f"    name: {yq(name)}\n"
            f"    aliases: [{al}]\n"
            f"    anchor_zh: \"\"   # 待写：按 comic-system 的 references/characters.md，从 ch{chapter:02d}/context.md 的外貌摘录写\n"
            f"    anchor_en: \"\"\n"
            f"    must_have: []\n"
            f"    forbidden: []\n"
            f"    ref_images: []\n"
            f"    seed: null\n"
            f"    source: {yq(src)}\n"
            f"    source_sha: {yq(src_sha)}\n"
            f"    first_chapter: {chapter}\n")


def add_stubs(comic: Path, stubs: list[str]) -> str:
    """把新角色的空卡插进 characters: 段末尾，保留原文件的注释和顺序。"""
    p = comic / "characters.yaml"
    block = "".join(stubs)
    if not p.exists():
        p.write_text("# 角色卡。规则见 comic-system 的 references/characters.md。novel-to-comic 只追加新角色，不改已有的。\n"
                     "characters:\n" + block + "\nsettings: {}\n", encoding="utf-8")
        return "新建"
    text = read(p)
    lines = text.splitlines(keepends=True)
    try:
        start = next(i for i, ln in enumerate(lines) if re.match(r"^characters:\s*(\{\}\s*)?(#.*)?$", ln))
    except StopIteration:
        new = text.rstrip() + "\ncharacters:\n" + block
    else:
        if re.match(r"^characters:\s*\{\}", lines[start]):
            lines[start] = "characters:\n"
        end = next((i for i in range(start + 1, len(lines)) if re.match(r"^\S", lines[i])), len(lines))
        while end > start + 1 and not lines[end - 1].strip():
            end -= 1
        if lines[end - 1] and not lines[end - 1].endswith("\n"):
            lines[end - 1] += "\n"
        new = "".join(lines[:end]) + block + "".join(lines[end:])
    data = yaml.safe_load(new)  # 写之前确认还能解析
    assert isinstance(data.get("characters"), dict)
    p.write_text(new, encoding="utf-8")
    return "追加"


# ---------------------------------------------------------------- scan

def cmd_scan(a) -> int:
    book = Path(a.book)
    chs = find_chapters(book)
    kind = ("oh-story 长篇" if (book / "正文").is_dir() else "短篇" if (book / "正文.md").exists() else "手工目录")
    extras = [n for n, ok in (("设定/角色", bool(character_files(book))),
                              ("追踪", (book / "追踪").is_dir()),
                              ("金手指账本", (book / "扩展" / "金手指账本.json").exists()),
                              ("人物已知事实", (book / "扩展" / "人物已知事实.json").exists())) if ok]
    print(f"{book}：{kind}，{len(chs)} 章；有 {'、'.join(extras) or '（无设定/追踪）'}")
    for c in chs:
        rel = c["path"].relative_to(book)
        card = "卡" if find_card(book, c["no"]) else "  "
        dup = f"（另有 {len(c['others'])} 个同章号文件，未选）" if c["others"] else ""
        print(f"  第{c['no']:03d}章 {card} {chars_of(read(c['path'])):>6} 字  {c['title'] or '（无标题）'}  {rel}{dup}")
    return 0 if chs else 1


# ---------------------------------------------------------------- pack

def cmd_pack(a) -> int:
    need_yaml()
    book, comic = Path(a.book).resolve(), Path(a.out).resolve()
    nos = parse_range(a.chapter)
    allch = {c["no"]: c for c in find_chapters(book)}
    missing = [n for n in nos if n not in allch]
    if missing:
        print(f"书里找不到第 {missing} 章。先跑 scan 看章号。")
        return 1
    chs = [allch[n] for n in nos]
    n0 = nos[0]
    out = comic / f"ch{n0:02d}"
    out.mkdir(parents=True, exist_ok=True)

    # 1. 正文
    parts = []
    for c in chs:
        body = read(c["path"]).strip()
        parts.append(f"<!-- 第{c['no']}章 {c['title']} · {c['path'].relative_to(book)} -->\n\n{body}\n")
    source = "\n\n".join(parts)
    sp = out / "source.md"
    changed = False
    if sp.exists() and read(sp) != source:
        changed = True
        (out / "source.prev.md").write_text(read(sp), encoding="utf-8")
        diff = difflib.unified_diff(read(sp).splitlines(), source.splitlines(), "上次打包", "这次", lineterm="", n=1)
        (out / "source.diff").write_text("\n".join(diff) + "\n", encoding="utf-8")
    sp.write_text(source, encoding="utf-8")

    # 2. 出场人物
    files = character_files(book)
    snaps = tracking_snapshots(book)
    cast = load_cast(comic)
    known = cast_names(cast)
    cand: dict[str, dict] = {}
    for name, f in files.items():
        cand[name] = {"file": f, "aliases": aliases_in(read(f))}
    for name in snaps:
        cand.setdefault(name, {"file": None, "aliases": []})
    for cid, c in cast.items():
        nm = (c or {}).get("name") or cid
        cand.setdefault(nm, {"file": None, "aliases": list((c or {}).get("aliases") or [])})
    appear = []
    for name, info in cand.items():
        cnt = sum(source.count(n) for n in [name] + info["aliases"])
        if cnt:
            appear.append((cnt, name, info))
    appear.sort(key=lambda x: -x[0])

    stubs, notes, cast_rows = [], [], []
    for cnt, name, info in appear:
        f = info["file"]
        src = str(f.relative_to(book)) if f else ""
        ssha = sha(f) if f else ""
        cid = next((known[n] for n in [name] + info["aliases"] if n in known), None)
        if cid is None:
            stubs.append(stub_text(name, info["aliases"], src, ssha, n0))
            state = "新角色，已加空卡，待写锚定"
            cid = name
        else:
            c = cast.get(cid) or {}
            state = "已定稿" if c.get("anchor_en") else "待写锚定"
            if c.get("source_sha") and ssha and c["source_sha"] != ssha:
                state += "；**设定文件在上次之后改过，核对锚定**"
                notes.append(f"{name} 的设定文件改过（{src}），核对角色卡锚定和 must_have。")
        cast_rows.append((cnt, name, cid, state, f, info["aliases"]))
    stub_mode = add_stubs(comic, stubs) if stubs else ""

    # 3. 章节卡
    cp = out / "card.json"
    card_src = None
    if len(nos) == 1:
        bc = find_card(book, n0)
        if bc:
            card_src = str(bc.relative_to(book))
            if not cp.exists():
                cp.write_text(read(bc), encoding="utf-8")
            elif read(cp) != read(bc):
                (out / "card.book.json").write_text(read(bc), encoding="utf-8")
                notes.append("书里的章节卡和漫画目录里的 card.json 不一样，新版放在 card.book.json，确认后替换。")
    else:
        for n in nos:
            bc = find_card(book, n)
            if bc:
                (out / f"card.{n:04d}.json").write_text(read(bc), encoding="utf-8")
        notes.append(f"多章合成一话：各章的卡放在 card.NNNN.json，合并成一张 card.json（chapter_no 写 {n0}）。")
    if not cp.exists():
        skeleton = {"_todo": "按 novel-system 的 references/chaishu.md 模式一填完，删掉这一行",
                    "book": book.name, "chapter_no": n0, "title": chs[0]["title"], "summary": "",
                    "beats": [], "payoff": {}, "ending_hook": {}, "golden_finger": {}, "info_gap": [],
                    "characters": [{"name": r[1], "role": "其他", "first_appear": False} for r in cast_rows]}
        cp.write_text(json.dumps(skeleton, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if not card_src and len(nos) == 1:
            notes.append("书里没有本章的章节卡，留了一张空卡 card.json，先填完再写分镜。")

    # 4. context.md
    knows, hidden = reader_knowledge(book, nos[-1])
    ts = load_json(book / "追踪" / "_tracking-state.json") or {}
    rc = (ts.get("context") or {}).get("recent_chapters") or []
    latest = max([x for x in rc if isinstance(x, int)], default=None)
    gf = golden_finger(book, nos)
    hits = rating_scan(source)
    fails, warns = judge(hits, a.rating)
    L = [f"# ch{n0:02d} 交接材料（自动生成，重新打包会覆盖；要记东西写到别的文件）", ""]
    L += [f"- 来源：{', '.join(f'第{c['no']}章《{c['title']}》' for c in chs)}，共 {chars_of(source)} 字",
          f"- 授权：{a.rights}　目标分级：{a.rating}　小说验收：{'已通过' if a.accepted else '未标记'}", ""]
    if changed:
        L += ["**正文和上次打包时不一样了**：改动见 source.diff，核对 chapter.json 里受影响的格子。", ""]
    if notes:
        L += ["## 要先处理", ""] + [f"- {x}" for x in notes] + [""]
    L += ["## 出场人物（按出现次数）", ""]
    for cnt, name, cid, state, f, al in cast_rows:
        L.append(f"### {name}（{cnt} 次，角色卡 id：`{cid}`，{state}）")
        if al:
            L.append(f"别名：{'、'.join(al)}")
        if f:
            L += [f"设定（{f.relative_to(book)}）外貌相关：", "", "```", appearance_excerpt(read(f)), "```"]
        st = snaps.get(name) or ""
        lines = manual_state_lines(book, name)
        if st or lines:
            m = re.search(r"第0*(\d+)章", st)
            snap_ch = int(m.group(1)) if m else latest
            later = bool(snap_ch and snap_ch > nos[-1])
            head = (f"追踪里的状态（写到第{snap_ch}章，比本话晚：只作参考，后面的变化别提前画出来）：" if later
                    else "当前状态：")
            L += [head, "", "```", (st[:500] + ("\n" if lines else "")) + "\n".join(lines), "```"]
            if not later and any(k in st + "".join(lines) for k in CHANGE_KEYS):
                L.append("**外形可能变过**（伤、发色、衣着）：这一话的格子别直接挂旧锚定，按 comic-system 的 "
                         "references/prompts.md「外形中途变了」处理，或在角色卡里加一个变体 id。")
        L.append("")
    if gf:
        L += ["## 金手指规则（画出来，别让读者看不懂）", ""] + gf + [""]
    if knows or hidden:
        L += ["## 读者此时知道 / 还不该知道", ""]
        L += [f"- 知道：{x}" for x in knows] + [f"- **还不该知道**（画面、旁白都别露）：{x}" for x in hidden] + [""]
    of = [p for n in nos for p in outline_files(book, n)]
    if of:
        L += ["## 细纲 / 节拍合同 / 计谋", ""]
        for p in of:
            L += [f"### {p.relative_to(book)}", "", read(p)[:1500].strip(), ""]
    L += [f"## 分级初筛（目标 {a.rating}，关键词初筛，只做提醒）", ""]
    if not hits:
        L.append("没扫到风险词。")
    for tag, rows in (("✗ 要处理", fails), ("！ 留意", warns)):
        for cat, i, snip in rows:
            L.append(f"- {tag} [{cat}] 第 {i} 段：…{snip}…")
    ok_rows = [h for h in hits if h not in fails and h not in warns]
    if ok_rows:
        L.append(f"- 本分级下可接受的命中 {len(ok_rows)} 处（{', '.join(sorted({h[0] for h in ok_rows}))}）")
    L += ["", "改编时：成人伤害未成年在任何分级都不行；要留全年龄，脏话、血腥、烟具、自伤改写或改成不伤人的反应镜头。",
          "见 novel-to-comic 的 references/rating.md。", ""]
    (out / "context.md").write_text("\n".join(L), encoding="utf-8")

    # 5. handoff.json
    hp = out / "handoff.json"
    old = load_json(hp) or {}
    ho = {
        "schema": SCHEMA,
        "book": os.path.relpath(book, comic),
        "chapters": [{"no": c["no"], "title": c["title"], "file": str(c["path"].relative_to(book)),
                      "sha": sha(c["path"]), "chars": chars_of(read(c["path"]))} for c in chs],
        "card_from": card_src,
        "characters": [{"name": r[1], "id": r[2], "count": r[0]} for r in cast_rows],
        "rights": a.rights if a.rights != "unknown" or not old.get("rights") else old["rights"],
        "rating": a.rating,
        "novel_accepted": bool(a.accepted or old.get("novel_accepted")),
        "packed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "pack_count": int(old.get("pack_count", 0)) + 1,
    }
    hp.write_text(json.dumps(ho, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"已打包 → {out}")
    print(f"  正文 {chars_of(source)} 字{'（和上次不同，见 source.diff）' if changed else ''}；出场 {len(cast_rows)} 人"
          + (f"，{len(stubs)} 个新角色{stub_mode}进 characters.yaml（待写锚定）" if stubs else ""))
    print(f"  章节卡：{'从书里复制' if card_src else '空卡待填'}；分级初筛（{a.rating}）：✗ {len(fails)} 处，！ {len(warns)} 处")
    for x in notes:
        print(f"  ！ {x}")
    if not a.accepted and not old.get("novel_accepted"):
        print("  ！ 这一章还没标记通过小说验收；先验收再改编，免得画完又改。通过后重跑加 --accepted。")
    print(f"下一步：读 {out.name}/context.md → 补角色锚定 → 写 {out.name}/chapter.json（comic-system 第 1–3 步）"
          f" → python3 {Path(__file__).name} check {a.out} --chapter {n0}")
    return 0


# ---------------------------------------------------------------- check

def load_fields() -> dict:
    for p in (SKILL.parent / "novel-system" / "templates" / "chapter-card.fields.json",
              Path(os.environ.get("NOVEL_SYSTEM_DIR", "/nonexistent")) / "templates" / "chapter-card.fields.json"):
        if p.exists():
            return json.loads(read(p))
    return {"required": ["chapter_no", "title", "summary", "beats", "ending_hook", "characters"], "enums": {},
            "must_draw_beats": ["冲突", "转折", "爽点兑现", "信息揭示", "战斗", "钩子"], "_fallback": True}


def get_path(obj, path):
    """'beats[].type' → 列表里每个元素的值"""
    vals = [obj]
    for part in path.split("."):
        nxt = []
        many = part.endswith("[]")
        key = part[:-2] if many else part
        for v in vals:
            if isinstance(v, dict) and key in v:
                x = v[key]
                if many and isinstance(x, list):
                    nxt += x
                elif not many:
                    nxt.append(x)
        vals = nxt
    return vals


def cmd_check(a) -> int:
    comic = Path(a.comic).resolve()
    n = int(a.chapter)
    d = comic / f"ch{n:02d}"
    bad, warn, ok = [], [], []
    ho = load_json(d / "handoff.json")
    if not ho:
        print(f"✗ {d}/handoff.json 不存在：先 pack。")
        return 1
    book = (comic / ho["book"]).resolve()

    # 正文是否过期
    for c in ho["chapters"]:
        p = book / c["file"]
        if not p.exists():
            warn.append(f"找不到书里的 {c['file']}（书目录挪了？）")
        elif sha(p) != c["sha"]:
            bad.append(f"第{c['no']}章正文在打包后改过：重跑 pack，看 source.diff，再对分镜")
    if not ho.get("novel_accepted"):
        warn.append("小说这章没标记验收通过（pack 加 --accepted）")

    # 章节卡
    fields = load_fields()
    if fields.get("_fallback"):
        warn.append("没找到 novel-system 的章节卡字段表，只查必填字段（把 novel-system 装在同一个 skills 目录下）")
    card = load_json(d / "card.json")
    beats_idx, last_beat, hook_type = {}, None, None
    if not card:
        bad.append("card.json 不存在或不是合法 JSON")
    elif card.get("_todo"):
        bad.append("card.json 还是空卡（有 _todo）：按章节卡格式填完")
    else:
        for k in fields["required"]:
            if card.get(k) in (None, "", [], {}):
                bad.append(f"章节卡缺 {k}")
        for path, allowed in fields.get("enums", {}).items():
            for v in get_path(card, path):
                if v not in allowed:
                    bad.append(f"章节卡 {path} = {v!r} 不在可选值里")
        for b in card.get("beats", []):
            if isinstance(b, dict) and "idx" in b:
                beats_idx[b["idx"]] = b.get("type")
        last_beat = max(beats_idx) if beats_idx else None
        hook_type = (card.get("ending_hook") or {}).get("type")
        if not bad:
            ok.append(f"章节卡完整（{len(beats_idx)} 拍）")

    # 分镜
    chap = load_json(d / "chapter.json")
    cast = load_cast(comic)
    if not chap:
        bad.append("chapter.json 还没写（comic-system 第 1–3 步 + references/page.md）")
    else:
        panels = [p for pg in chap.get("pages", []) for p in pg.get("panels", [])]
        used_beats = {p.get("beat") for p in panels if p.get("beat") is not None}
        if beats_idx:
            if not used_beats:
                warn.append("格子都没写 beat（对应章节卡第几拍），没法查节拍覆盖")
            else:
                must = set(fields.get("must_draw_beats", []))
                for i, t in sorted(beats_idx.items()):
                    if t in must and i not in used_beats:
                        bad.append(f"章节卡第 {i} 拍（{t}）没有任何格子")
                if hook_type and hook_type != "平收无钩子" and panels and panels[-1].get("beat") != last_beat:
                    warn.append(f"最后一格不是章尾钩子那一拍（第 {last_beat} 拍）")
        for p in panels:
            pid = p.get("id", "?")
            if not p.get("image"):
                pr = p.get("prompt", "")
                if not pr.strip() or "TODO" in pr or "待写" in pr:
                    bad.append(f"{pid} 没写提示词")
            for cid in p.get("cast", []):
                c = cast.get(cid)
                if c is None:
                    bad.append(f"{pid} 的角色 {cid} 不在 characters.yaml")
                elif not (c or {}).get("anchor_en"):
                    bad.append(f"{pid} 的角色 {cid} 还没写 anchor_en（锚定短语）")
            bubbles = [it for it in p.get("items", []) if it.get("type") in ("speech", "shout", "thought")]
            if len(bubbles) > 2:
                warn.append(f"{pid} 有 {len(bubbles)} 个气泡（一格最多 2 个）")
            for it in p.get("items", []):
                t = re.sub(r"\s", "", it.get("text", ""))
                if it.get("type") in ("speech", "shout", "thought") and len(t) > 15:
                    warn.append(f"{pid} 气泡超过 15 字：{t[:20]}…")
        roles = {c.get("name"): c.get("role") for c in (card or {}).get("characters", []) if isinstance(c, dict)}
        names = cast_names(cast)
        drawn = {cid for p in panels for cid in p.get("cast", [])}
        for nm, role in roles.items():
            if role in ("主角", "对手") and names.get(nm) and names[nm] not in drawn:
                warn.append(f"{role}「{nm}」整话没有一格挂他的角色卡")
        if panels and not bad:
            ok.append(f"分镜 {len(chap.get('pages', []))} 页 {len(panels)} 格")

        # 分级：画面里实际出现的字和提示词
        text = "\n".join([it.get("text", "") for p in panels for it in p.get("items", [])] +
                         [p.get("prompt", "") for p in panels])
        fails, warns = judge(rating_scan(text), ho.get("rating", "all-ages"))
        for cat, i, snip in fails:
            (bad if a.stage == "publish" else warn).append(f"分级（{ho.get('rating')}）[{cat}]：…{snip}…")
        for cat, i, snip in warns:
            warn.append(f"分级留意 [{cat}]：…{snip}…")
        # 读者还不该知道的事，有没有写进字里
        _, hidden = reader_knowledge(book, ho["chapters"][-1]["no"])
        for h in hidden:
            fact = h.split(" ", 1)[-1]
            if len(fact) >= 4 and fact in text:
                bad.append(f"画面文字提前露了读者还不该知道的事：{fact}")

    # 角色设定是否在定稿后改过
    for cid, c in cast.items():
        c = c or {}
        if c.get("source") and c.get("source_sha"):
            p = book / c["source"]
            if p.exists() and sha(p) != c["source_sha"]:
                warn.append(f"角色 {cid} 的设定文件改过（{c['source']}）：核对锚定后把 source_sha 改成 {sha(p)}")

    if a.stage == "publish":
        if ho.get("rights") not in ("own", "licensed"):
            bad.append("授权没写明（pack 加 --rights own 或 licensed）")
        else:
            ok.append(f"授权：{ho['rights']}")

    for x in ok:
        print(f"✓ {x}")
    for x in warn:
        print(f"！ {x}")
    for x in bad:
        print(f"✗ {x}")
    print(f"ch{n:02d}（{a.stage}）：{'可以往下走' if not bad else f'{len(bad)} 项要先改'}")
    return 1 if bad else 0


# ---------------------------------------------------------------- status

def cmd_status(a) -> int:
    comic = Path(a.comic).resolve()
    rows = []
    for d in sorted(comic.glob("ch*")):
        if not d.is_dir() or not re.fullmatch(r"ch\d+", d.name):
            continue
        ho = load_json(d / "handoff.json") or {}
        stale = "—"
        if ho:
            book = (comic / ho["book"]).resolve()
            stale = "过期" if any((book / c["file"]).exists() and sha(book / c["file"]) != c["sha"]
                                for c in ho["chapters"]) else "最新"
        card = load_json(d / "card.json")
        card_s = "—" if card is None else ("待填" if card.get("_todo") else "有")
        chap = load_json(d / "chapter.json")
        prom = load_json(d / "prompts.json")
        want = len(prom) if isinstance(prom, list) else 0
        have = sum(1 for p in (prom or []) if isinstance(p, dict) and (d / p.get("file", "")).exists()) if want else 0
        pages = len(list(d.glob("pages/page*.jpg")))
        npg = len(chap.get("pages", [])) if chap else 0
        rows.append((d.name, "有" if ho else "—", card_s, f"{npg} 页" if chap else "—",
                     f"{have}/{want}" if want else "—", f"{pages}/{npg}" if npg else "—", stale,
                     ho.get("rating", "—"), ho.get("rights", "—")))
    if not rows:
        print("还没有任何一话。先 pack。")
        return 1
    head = ("话", "打包", "章节卡", "分镜", "图", "成页", "正文", "分级", "授权")
    print(" | ".join(head))
    for r in rows:
        print(" | ".join(r))
    return 0


def main(argv=None) -> int:
    _utf8()
    ap = argparse.ArgumentParser(description="小说 → 漫画交接", formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__)
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("scan")
    s.add_argument("book")
    s.set_defaults(func=cmd_scan)
    p = sub.add_parser("pack")
    p.add_argument("book")
    p.add_argument("--chapter", required=True, help="章号，或 3-4")
    p.add_argument("--out", required=True, help="漫画目录（放 characters.yaml 和 chNN/ 的地方）")
    p.add_argument("--rights", choices=["own", "licensed", "unknown"], default="unknown")
    p.add_argument("--rating", choices=list(RATING_POLICY), default="all-ages")
    p.add_argument("--accepted", action="store_true")
    p.set_defaults(func=cmd_pack)
    c = sub.add_parser("check")
    c.add_argument("comic")
    c.add_argument("--chapter", required=True)
    c.add_argument("--stage", choices=["draw", "publish"], default="draw")
    c.set_defaults(func=cmd_check)
    st = sub.add_parser("status")
    st.add_argument("comic")
    st.set_defaults(func=cmd_status)
    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 0
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())

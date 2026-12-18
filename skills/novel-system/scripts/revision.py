#!/usr/bin/env python3
"""修改与偏好采集：把你每一次修改变成数据。

在书项目根目录运行（默认写入 修改库/）：

  # 1. AI 写完一章、你动手改之前，先存原稿
  python tools/revision.py snapshot 正文/第012章_标题.md

  # 2. 你改完之后，记录这次修改
  python tools/revision.py record 正文/第012章_标题.md --reason "结尾总结腔，改成动作收尾" --tag 套话 --tag 结尾 --minutes 35

  # 3. 同一细纲的几个版本，记录你的选择（两两偏好，用于校准 AI 评审）
  python tools/revision.py prefer --a 草稿/v1.md --b 草稿/v2.md --winner a --reason "v2 反派降智"

  # 4. 看趋势：修改率、耗时、常见问题；--threshold 判断是否接近可以全自动
  python tools/revision.py stats --window 20 --threshold 0.05

  # 5. 从你删掉的词句里统计"套话候选"
  python tools/revision.py phrases --top 40
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import shutil
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

TAGS = ("套话", "节奏", "人设", "逻辑", "降智", "设定", "文笔", "对话", "结尾", "开头", "信息差", "其他")
CH_RE = re.compile(r"第0*(\d+)章")


def _utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def count_chars(text: str) -> int:
    return sum(1 for ch in text if not ch.isspace())


def edit_ratio(a: str, b: str) -> float:
    """0 = 一字未改，1 = 完全重写。按非空白字符计算。"""
    a2 = "".join(a.split())
    b2 = "".join(b.split())
    if not a2 and not b2:
        return 0.0
    return round(1 - difflib.SequenceMatcher(None, a2, b2, autojunk=False).ratio(), 4)


def removed_segments(a: str, b: str, lo: int = 2, hi: int = 24) -> list[str]:
    """AI 原稿里被你删掉或替换掉的短片段。"""
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out = []
    for op, i1, i2, _j1, _j2 in sm.get_opcodes():
        if op in ("delete", "replace"):
            seg = a[i1:i2].strip()
            if lo <= len(seg) <= hi and "\n" not in seg:
                out.append(seg)
    return out


def append_jsonl(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


class Store:
    def __init__(self, root: Path):
        self.root = root
        self.drafts = root / "原稿"
        self.finals = root / "终稿"
        self.diffs = root / "diff"
        self.log = root / "修改记录.jsonl"
        self.prefs = root / "偏好.jsonl"

    def draft_path(self, chapter_file: Path) -> Path:
        return self.drafts / chapter_file.name


def chapter_of(path: Path, explicit: int | None) -> int | None:
    if explicit:
        return explicit
    m = CH_RE.search(path.name)
    return int(m.group(1)) if m else None


def cmd_snapshot(args, st: Store) -> int:
    src = Path(args.file)
    if not src.exists():
        print(f"找不到 {src}")
        return 2
    dst = st.draft_path(src)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and not args.force:
        if read_text(dst) == read_text(src):
            print("原稿已存过，内容相同")
            return 0
        print(f"{dst} 已有原稿。如果这是新的 AI 重写版本，加 --force 覆盖（旧原稿会改名保留）")
        return 1
    if dst.exists():
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        dst.rename(dst.with_name(f"{dst.stem}.{stamp}{dst.suffix}"))
    shutil.copyfile(src, dst)
    print(f"已存原稿：{dst}（{count_chars(read_text(src))} 字）")
    return 0


def cmd_record(args, st: Store) -> int:
    src = Path(args.file)
    draft = st.draft_path(src)
    if not draft.exists():
        print(f"没有找到原稿 {draft}。请在修改前先运行 snapshot")
        return 1
    bad = [t for t in (args.tag or []) if t not in TAGS]
    if bad:
        print(f"未知标签：{', '.join(bad)}。可用：{'/'.join(TAGS)}")
        return 2
    a, b = read_text(draft), read_text(src)
    ratio = edit_ratio(a, b)
    st.diffs.mkdir(parents=True, exist_ok=True)
    st.finals.mkdir(parents=True, exist_ok=True)
    diff = difflib.unified_diff(a.splitlines(), b.splitlines(), "AI原稿", "终稿", lineterm="")
    (st.diffs / f"{src.stem}.diff").write_text("\n".join(diff) + "\n", encoding="utf-8")
    shutil.copyfile(src, st.finals / src.name)
    row = {
        "file": src.as_posix(),
        "chapter": chapter_of(src, args.chapter),
        "ai_chars": count_chars(a),
        "final_chars": count_chars(b),
        "edit_ratio": ratio,
        "reasons": args.reason or [],
        "tags": args.tag or [],
        "minutes": args.minutes,
        "cost_usd": args.cost,
        "model": args.model,
        "at": now_iso(),
    }
    append_jsonl(st.log, row)
    print(f"已记录：修改率 {ratio:.1%}，AI {row['ai_chars']} 字 → 终稿 {row['final_chars']} 字")
    return 0


def cmd_prefer(args, st: Store) -> int:
    for f in (args.a, args.b):
        if not Path(f).exists():
            print(f"找不到 {f}")
            return 2
    row = {
        "a": args.a, "b": args.b, "winner": args.winner,
        "reason": args.reason, "tags": args.tag or [], "context": args.context,
        "a_chars": count_chars(read_text(Path(args.a))),
        "b_chars": count_chars(read_text(Path(args.b))),
        "at": now_iso(),
    }
    append_jsonl(st.prefs, row)
    print(f"已记录偏好：选 {args.winner}")
    return 0


def summarize(rows: list[dict], window: int, threshold: float | None) -> dict:
    recent = rows[-window:] if window else rows
    ratios = [r["edit_ratio"] for r in recent]
    minutes = [r["minutes"] for r in rows if r.get("minutes")]
    tags = Counter(t for r in recent for t in r.get("tags", []))
    out = {
        "chapters_recorded": len(rows),
        "window": len(recent),
        "mean_edit_ratio": round(sum(ratios) / len(ratios), 4) if ratios else None,
        "total_minutes": sum(minutes),
        "mean_minutes": round(sum(minutes) / len(minutes), 1) if minutes else None,
        "total_cost_usd": round(sum(r.get("cost_usd") or 0 for r in rows), 4),
        "top_tags": tags.most_common(8),
    }
    if threshold is not None:
        streak = 0
        for r in reversed(rows):
            if r["edit_ratio"] < threshold:
                streak += 1
            else:
                break
        out["below_threshold_streak"] = streak
        out["switch_signal"] = bool(window) and streak >= window
    return out


def cmd_stats(args, st: Store) -> int:
    rows = read_jsonl(st.log)
    prefs = read_jsonl(st.prefs)
    if not rows:
        print("还没有修改记录")
        return 0
    s = summarize(rows, args.window, args.threshold)
    if args.json:
        print(json.dumps(s, ensure_ascii=False, indent=2))
        return 0
    print(f"已记录 {s['chapters_recorded']} 章；最近 {s['window']} 章平均修改率 {s['mean_edit_ratio']:.1%}")
    if s["mean_minutes"] is not None:
        print(f"修改耗时：共 {s['total_minutes']} 分钟，平均每章 {s['mean_minutes']} 分钟")
    if s["total_cost_usd"]:
        print(f"模型花费：共 ${s['total_cost_usd']}")
    if s["top_tags"]:
        print("最常见问题：" + "、".join(f"{t}×{n}" for t, n in s["top_tags"]))
    print("修改率走势（旧→新）：" + " ".join(f"{r['edit_ratio']:.0%}" for r in rows[-args.window:]))
    if args.threshold is not None:
        print(f"连续 {s['below_threshold_streak']} 章修改率低于 {args.threshold:.0%}"
              + ("，达到切换信号（还需结合评审一致率和盲测）" if s["switch_signal"] else ""))
    if prefs:
        print(f"两两偏好记录：{len(prefs)} 条")
    return 0


def cmd_phrases(args, st: Store) -> int:
    counter: Counter = Counter()
    if not st.finals.exists():
        print("还没有终稿记录")
        return 0
    for final in sorted(st.finals.glob("*")):
        draft = st.drafts / final.name
        if draft.exists():
            counter.update(removed_segments(read_text(draft), read_text(final)))
    rows = [(seg, n) for seg, n in counter.most_common() if n >= args.min_count][: args.top]
    if not rows:
        print("还没有重复出现的删除片段")
        return 0
    print("你反复删掉的片段（套话候选，确认后加入去 AI 味清单）：")
    for seg, n in rows:
        print(f"  {n:>3} × {seg}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="修改与偏好采集")
    p.add_argument("--store", default="修改库", help="数据目录，默认 修改库/")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("snapshot", help="存 AI 原稿（修改前运行）")
    s.add_argument("file")
    s.add_argument("--force", action="store_true")
    s.set_defaults(func=cmd_snapshot)

    r = sub.add_parser("record", help="记录一次修改（修改后运行）")
    r.add_argument("file")
    r.add_argument("--reason", action="append", help="修改原因，可多次")
    r.add_argument("--tag", action="append", help=f"问题标签：{'/'.join(TAGS)}")
    r.add_argument("--minutes", type=float, help="这章花了多少分钟修改")
    r.add_argument("--cost", type=float, help="这章的模型花费（美元）")
    r.add_argument("--model", help="写这章用的模型")
    r.add_argument("--chapter", type=int, help="章节号（默认从文件名的 第N章 推断）")
    r.set_defaults(func=cmd_record)

    pf = sub.add_parser("prefer", help="记录两个版本中你选哪个")
    pf.add_argument("--a", required=True)
    pf.add_argument("--b", required=True)
    pf.add_argument("--winner", choices=("a", "b", "tie"), required=True)
    pf.add_argument("--reason", required=True)
    pf.add_argument("--tag", action="append")
    pf.add_argument("--context", help="例如 第12章细纲 / 金手指脑暴")
    pf.set_defaults(func=cmd_prefer)

    st = sub.add_parser("stats", help="修改率、耗时、常见问题")
    st.add_argument("--window", type=int, default=20)
    st.add_argument("--threshold", type=float, help="修改率阈值，如 0.05")
    st.add_argument("--json", action="store_true")
    st.set_defaults(func=cmd_stats)

    ph = sub.add_parser("phrases", help="统计你反复删掉的片段")
    ph.add_argument("--top", type=int, default=40)
    ph.add_argument("--min-count", type=int, default=2)
    ph.set_defaults(func=cmd_phrases)
    return p


def main(argv: list[str] | None = None) -> int:
    _utf8_stdout()
    args = build_parser().parse_args(argv)
    return args.func(args, Store(Path(args.store)))


if __name__ == "__main__":
    sys.exit(main())

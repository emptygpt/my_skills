#!/usr/bin/env python3
"""金手指账本 + 人物已知事实：记账、查询、校验。

在书项目根目录运行（默认读写 扩展/ 目录）：

  python tools/ledger.py check                       # 校验两本账，有错误则退出码 1
  python tools/ledger.py show                        # 金手指次数、资源的当前值
  python tools/ledger.py use --chapter 12 --counter 重开次数 --delta 1 --reason "被对手毒杀"
  python tools/ledger.py use --chapter 12 --resource 寿元 --delta -5 --reason "燃寿施法"
  python tools/ledger.py use --chapter 13 --feedback --reason "金手指提示新天赋"
  python tools/ledger.py lock [--force --reason "..."]   # 锁定金手指规则和次数上限
  python tools/ledger.py fact add --id K7 --fact "师姐是世尊分身" --since 30 --truth 作者真相
  python tools/ledger.py fact learn --id K7 --who 主角 --at 45
  python tools/ledger.py knows --who 主角 --at 40     # 某人在某章时知道什么
  python tools/ledger.py gap --a 主角 --b 对手 --at 40  # 信息差：A 知道而 B 不知道

设计原则：
- 次数和资源的"当前值"不手填，只由 usage_log 推导，避免两处记账不一致。
- usage_log 只能按章节往后追加（不回改）。
- 锁定的规则改动会被 check 拦下；确需修改用 lock --force 并写理由，留下记录。
- 已知事实只能追加（append-only），与 git 中上一次提交对比校验。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

LEDGER_SCHEMA = "novel-ext/ledger@1"
KNOWLEDGE_SCHEMA = "novel-ext/knowledge@1"
LEDGER_FILE = "金手指账本.json"
KNOWLEDGE_FILE = "人物已知事实.json"
TRUTH_KINDS = ("作者真相", "公开事实", "表象", "误导")


def _utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    tmp.replace(path)


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


# ---------------------------------------------------------------- 金手指账本

def locked_digest(ledger: dict) -> str:
    gf = ledger.get("golden_finger", {})
    rules = sorted(
        ({"id": r.get("id"), "text": r.get("text")} for r in gf.get("rules", []) if r.get("locked")),
        key=lambda r: str(r["id"]),
    )
    counters = {k: v.get("max") for k, v in sorted(gf.get("counters", {}).items())}
    payload = json.dumps({"rules": rules, "counters_max": counters}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def derive(ledger: dict) -> tuple[dict, dict]:
    """Return (counter_used, resource_value) derived from usage_log."""
    gf = ledger.get("golden_finger", {})
    used = {name: spec.get("start", 0) for name, spec in gf.get("counters", {}).items()}
    values = {name: spec.get("start", 0) for name, spec in ledger.get("resources", {}).items()}
    for e in ledger.get("usage_log", []):
        if "counter" in e and e["counter"] in used:
            used[e["counter"]] += e.get("delta", 0)
        if "resource" in e and e["resource"] in values:
            values[e["resource"]] += e.get("delta", 0)
    return used, values


def check_ledger(ledger: dict, current_chapter: int | None = None) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if ledger.get("schema") != LEDGER_SCHEMA:
        errors.append(f"账本 schema 应为 {LEDGER_SCHEMA}，实际是 {ledger.get('schema')!r}")
    gf = ledger.get("golden_finger", {})
    counters = gf.get("counters", {})
    resources = ledger.get("resources", {})

    ids = [r.get("id") for r in gf.get("rules", [])]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        errors.append(f"规则编号重复：{', '.join(sorted(map(str, dup)))}")
    for r in gf.get("rules", []):
        if not r.get("id") or not r.get("text"):
            errors.append(f"规则缺少 id 或 text：{r}")

    digest = ledger.get("locked_digest")
    if digest and digest != locked_digest(ledger):
        errors.append("锁定的金手指规则或次数上限被改动了。确需修改：改完后运行 lock --force --reason \"原因\"")

    last_chapter = None
    for i, e in enumerate(ledger.get("usage_log", []), 1):
        where = f"usage_log 第 {i} 条"
        ch = e.get("chapter")
        if not isinstance(ch, int) or ch < 1:
            errors.append(f"{where}：chapter 必须是正整数")
            continue
        if last_chapter is not None and ch < last_chapter:
            errors.append(f"{where}：第 {ch} 章排在第 {last_chapter} 章之后。账本只能往后记，不回改")
        last_chapter = ch
        if not e.get("reason"):
            warnings.append(f"{where}（第 {ch} 章）：没写原因")
        if "counter" in e and e["counter"] not in counters:
            errors.append(f"{where}：未定义的次数项 {e['counter']!r}")
        if "resource" in e and e["resource"] not in resources:
            errors.append(f"{where}：未定义的资源 {e['resource']!r}")
        if ("counter" in e or "resource" in e) and not isinstance(e.get("delta"), (int, float)):
            errors.append(f"{where}：delta 必须是数字")

    used, values = derive(ledger)
    for name, spec in counters.items():
        mx = spec.get("max")
        if used[name] < 0:
            errors.append(f"次数项 {name} 已用 {used[name]}，小于 0")
        if mx is not None and used[name] > mx:
            errors.append(f"次数项 {name} 已用 {used[name]}，超过上限 {mx}")
        elif mx is not None and mx - used[name] <= max(1, mx // 10):
            warnings.append(f"次数项 {name} 只剩 {mx - used[name]} 次")
    for name, spec in resources.items():
        v = values[name]
        if spec.get("min") is not None and v < spec["min"]:
            errors.append(f"资源 {name} 当前 {v}，低于下限 {spec['min']}")
        if spec.get("max") is not None and v > spec["max"]:
            errors.append(f"资源 {name} 当前 {v}，高于上限 {spec['max']}")

    every = gf.get("feedback_every_n_chapters")
    if every and current_chapter:
        shown = [e["chapter"] for e in ledger.get("usage_log", [])
                 if isinstance(e.get("chapter"), int) and ("counter" in e or e.get("feedback"))]
        last = max(shown) if shown else 0
        if current_chapter - last > every:
            warnings.append(f"金手指已经 {current_chapter - last} 章没有体现（约定每 {every} 章至少一次）")
    return errors, warnings


# ---------------------------------------------------------------- 已知事实

def git_baseline(path: Path) -> dict | None:
    """Return the file as of git HEAD, or None if unavailable."""
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=path.parent,
                             capture_output=True, text=True, encoding="utf-8")
        if top.returncode != 0:
            return None
        rel = path.resolve().relative_to(Path(top.stdout.strip()).resolve()).as_posix()
        shown = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=path.parent,
                               capture_output=True, text=True, encoding="utf-8")
        if shown.returncode != 0:
            return None
        return json.loads(shown.stdout)
    except (OSError, ValueError):
        return None


def check_knowledge(know: dict, baseline: dict | None) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if know.get("schema") != KNOWLEDGE_SCHEMA:
        errors.append(f"已知事实 schema 应为 {KNOWLEDGE_SCHEMA}，实际是 {know.get('schema')!r}")
    facts = know.get("facts", [])
    ids = [f.get("id") for f in facts]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        errors.append(f"事实编号重复：{', '.join(sorted(map(str, dup)))}")
    for f in facts:
        fid = f.get("id")
        if not fid or not f.get("fact"):
            errors.append(f"事实缺少 id 或 fact：{f}")
            continue
        if f.get("truth") and f["truth"] not in TRUTH_KINDS:
            errors.append(f"{fid}：truth 只能是 {'/'.join(TRUTH_KINDS)}")
        if not isinstance(f.get("since_chapter"), int):
            errors.append(f"{fid}：since_chapter 必须是整数")
        whos = [k.get("who") for k in f.get("known_by", [])]
        if len(whos) != len(set(whos)):
            errors.append(f"{fid}：known_by 里同一人出现多次")
        for k in f.get("known_by", []):
            if not k.get("who") or not isinstance(k.get("since"), int):
                errors.append(f"{fid}：known_by 每项要有 who 和整数 since")
    if baseline:
        now = {f.get("id"): f for f in facts}
        for old in baseline.get("facts", []):
            fid = old.get("id")
            cur = now.get(fid)
            if cur is None:
                errors.append(f"{fid}：已提交的事实被删除了（已知事实只能追加）")
                continue
            if cur.get("fact") != old.get("fact"):
                errors.append(f"{fid}：已提交的事实内容被改动（只能追加新事实来修正）")
            cur_known = {(k.get("who"), k.get("since")) for k in cur.get("known_by", [])}
            for k in old.get("known_by", []):
                if (k.get("who"), k.get("since")) not in cur_known:
                    errors.append(f"{fid}：{k.get('who')} 在第 {k.get('since')} 章得知的记录被删改")
    else:
        warnings.append("没有找到 git 中的上一版已知事实，本次跳过只追加校验")
    return errors, warnings


def known_by(know: dict, who: str, at: int) -> list[dict]:
    out = []
    for f in know.get("facts", []):
        for k in f.get("known_by", []):
            if k.get("who") == who and isinstance(k.get("since"), int) and k["since"] <= at:
                out.append(f)
                break
    return out


# ---------------------------------------------------------------- CLI

def cmd_check(args) -> int:
    d = Path(args.dir)
    errors: list[str] = []
    warnings: list[str] = []
    lp, kp = d / LEDGER_FILE, d / KNOWLEDGE_FILE
    if lp.exists():
        e, w = check_ledger(load_json(lp), args.current_chapter)
        errors += [f"[账本] {x}" for x in e]
        warnings += [f"[账本] {x}" for x in w]
    else:
        errors.append(f"找不到 {lp}")
    if kp.exists():
        e, w = check_knowledge(load_json(kp), None if args.no_git else git_baseline(kp))
        errors += [f"[已知事实] {x}" for x in e]
        warnings += [f"[已知事实] {x}" for x in w]
    else:
        errors.append(f"找不到 {kp}")
    for w in warnings:
        print(f"提醒  {w}")
    for e in errors:
        print(f"错误  {e}")
    print("通过" if not errors else f"未通过：{len(errors)} 个错误")
    return 1 if errors else 0


def cmd_show(args) -> int:
    ledger = load_json(Path(args.dir) / LEDGER_FILE)
    gf = ledger.get("golden_finger", {})
    used, values = derive(ledger)
    print(f"金手指：{gf.get('name', '未命名')}")
    for r in gf.get("rules", []):
        print(f"  {'[锁]' if r.get('locked') else '    '} {r.get('id')}: {r.get('text')}")
    for name, spec in gf.get("counters", {}).items():
        mx = spec.get("max")
        print(f"  次数 {name}：已用 {used[name]}" + (f" / 上限 {mx}，剩 {mx - used[name]}" if mx is not None else ""))
    for name, spec in ledger.get("resources", {}).items():
        print(f"  资源 {name}：{values[name]}{spec.get('unit', '')}")
    log = ledger.get("usage_log", [])
    if log:
        print(f"  最近记账：第 {log[-1]['chapter']} 章 · {log[-1].get('reason', '')}")
    return 0


def cmd_use(args) -> int:
    p = Path(args.dir) / LEDGER_FILE
    ledger = load_json(p)
    entry: dict = {"chapter": args.chapter, "reason": args.reason, "at": now_iso()}
    if args.counter:
        entry.update(counter=args.counter, delta=args.delta)
    elif args.resource:
        entry.update(resource=args.resource, delta=args.delta)
    elif args.feedback:
        entry["feedback"] = True
    else:
        print("需要 --counter、--resource 或 --feedback 之一")
        return 2
    trial = dict(ledger, usage_log=ledger.get("usage_log", []) + [entry])
    errors, warnings = check_ledger(trial)
    if errors:
        for e in errors:
            print(f"错误  {e}")
        print("未记账")
        return 1
    save_json(p, trial)
    for w in warnings:
        print(f"提醒  {w}")
    print("已记账")
    return 0


def cmd_lock(args) -> int:
    p = Path(args.dir) / LEDGER_FILE
    ledger = load_json(p)
    if ledger.get("locked_digest") and ledger["locked_digest"] != locked_digest(ledger) and not args.force:
        print("锁定内容已被改动。确认是有意修改，请加 --force --reason \"原因\"")
        return 1
    if args.force and not args.reason:
        print("--force 需要同时写 --reason")
        return 2
    for r in ledger.get("golden_finger", {}).get("rules", []):
        r["locked"] = True
    old = ledger.get("locked_digest")
    ledger["locked_digest"] = locked_digest(ledger)
    if old and old != ledger["locked_digest"]:
        ledger.setdefault("lock_history", []).append({"at": now_iso(), "reason": args.reason})
    save_json(p, ledger)
    print("已锁定金手指规则和次数上限")
    return 0


def cmd_fact(args) -> int:
    p = Path(args.dir) / KNOWLEDGE_FILE
    know = load_json(p)
    facts = know.setdefault("facts", [])
    if args.action == "add":
        if any(f.get("id") == args.id for f in facts):
            print(f"{args.id} 已存在")
            return 1
        f = {"id": args.id, "fact": args.fact, "truth": args.truth, "since_chapter": args.since,
             "known_by": [{"who": w, "since": args.since} for w in (args.who or [])]}
        facts.append(f)
    else:  # learn
        f = next((x for x in facts if x.get("id") == args.id), None)
        if f is None:
            print(f"找不到 {args.id}")
            return 1
        if any(k.get("who") == args.who for k in f.get("known_by", [])):
            print(f"{args.who} 已经知道 {args.id}")
            return 1
        f.setdefault("known_by", []).append({"who": args.who, "since": args.at})
    errors, _ = check_knowledge(know, None)
    if errors:
        for e in errors:
            print(f"错误  {e}")
        return 1
    save_json(p, know)
    print("已记录")
    return 0


def cmd_knows(args) -> int:
    know = load_json(Path(args.dir) / KNOWLEDGE_FILE)
    rows = known_by(know, args.who, args.at)
    print(f"{args.who} 在第 {args.at} 章时知道 {len(rows)} 条：")
    for f in rows:
        print(f"  {f['id']} [{f.get('truth', '')}] {f['fact']}")
    return 0


def cmd_gap(args) -> int:
    know = load_json(Path(args.dir) / KNOWLEDGE_FILE)
    a = {f["id"]: f for f in known_by(know, args.a, args.at)}
    b = {f["id"] for f in known_by(know, args.b, args.at)}
    rows = [f for fid, f in a.items() if fid not in b]
    print(f"第 {args.at} 章，{args.a} 知道而 {args.b} 不知道的 {len(rows)} 条：")
    for f in rows:
        print(f"  {f['id']} [{f.get('truth', '')}] {f['fact']}")
    return 0


def _number(text: str) -> int | float:
    value = float(text)
    return int(value) if value.is_integer() else value


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="金手指账本与人物已知事实")
    p.add_argument("--dir", default="扩展", help="账本目录，默认 扩展/")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="校验两本账")
    c.add_argument("--current-chapter", type=int, help="当前写到第几章，用于检查金手指是否太久没体现")
    c.add_argument("--no-git", action="store_true", help="不和 git 上一版对比")
    c.set_defaults(func=cmd_check)

    s = sub.add_parser("show", help="显示金手指和资源当前值")
    s.set_defaults(func=cmd_show)

    u = sub.add_parser("use", help="记一笔金手指或资源变化")
    u.add_argument("--chapter", type=int, required=True)
    g = u.add_mutually_exclusive_group(required=True)
    g.add_argument("--counter")
    g.add_argument("--resource")
    g.add_argument("--feedback", action="store_true", help="金手指本章有体现，但不消耗次数")
    u.add_argument("--delta", type=_number, default=1, help="变化量，默认 1；资源减少写负数")
    u.add_argument("--reason", required=True)
    u.set_defaults(func=cmd_use)

    lk = sub.add_parser("lock", help="锁定金手指规则和次数上限")
    lk.add_argument("--force", action="store_true")
    lk.add_argument("--reason")
    lk.set_defaults(func=cmd_lock)

    f = sub.add_parser("fact", help="追加已知事实")
    fsub = f.add_subparsers(dest="action", required=True)
    fa = fsub.add_parser("add")
    fa.add_argument("--id", required=True)
    fa.add_argument("--fact", required=True)
    fa.add_argument("--since", type=int, required=True, help="这件事在第几章成立")
    fa.add_argument("--truth", choices=TRUTH_KINDS, default="作者真相")
    fa.add_argument("--who", action="append", help="此时已经知道的人，可多次")
    fl = fsub.add_parser("learn")
    fl.add_argument("--id", required=True)
    fl.add_argument("--who", required=True)
    fl.add_argument("--at", type=int, required=True)
    f.set_defaults(func=cmd_fact)

    k = sub.add_parser("knows", help="某人在某章时知道什么")
    k.add_argument("--who", required=True)
    k.add_argument("--at", type=int, required=True)
    k.set_defaults(func=cmd_knows)

    gp = sub.add_parser("gap", help="信息差：A 知道而 B 不知道")
    gp.add_argument("--a", required=True)
    gp.add_argument("--b", required=True)
    gp.add_argument("--at", type=int, required=True)
    gp.set_defaults(func=cmd_gap)
    return p


def main(argv: list[str] | None = None) -> int:
    _utf8_stdout()
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except FileNotFoundError as e:
        print(f"找不到文件：{e.filename}。请在书项目根目录运行，或用 --dir 指定账本目录")
        return 2
    except json.JSONDecodeError as e:
        print(f"JSON 格式错误：{e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())

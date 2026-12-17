#!/usr/bin/env python3
"""教训本：出错 → 记一条 → 写回技能 → 验证 → 标记已并入。

LESSONS.md 在技能根目录，每条一个小节，人和脚本都能读：

    ### L-20261217-01 · prompts · 待并入
    - 时间：2026-12-17
    - 现象：……
    - 根因：……
    - 改法：……
    - 规则：以后要守的一句话
    - 写进：references/prompts.md

状态只有三种：待分析（自动捕获、还没找根因）→ 待并入（找到根因和规则、还没写进技能）→ 已并入。

用法：
  python3 lessons.py add --area prompts --symptom ... --cause ... --fix ... --rule ... --file references/prompts.md
  python3 lessons.py run -- python3 scripts/compose.py storyboard.json   失败时自动记一条「待分析」
  python3 lessons.py list [--status 待并入]
  python3 lessons.py update L-20261217-01 --cause ... --rule ... --file ...   补全一条
  python3 lessons.py merge L-20261217-01    检查规则已写进目标文件，再标记已并入
  python3 lessons.py check                  列出没收尾的条目；已并入的规则不在文件里就报错（退出码 1）

只用 Python 自带库。记录前会把像 key、token、邮箱、本机用户目录的内容换成 [已隐去]。
"""
import argparse, datetime, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOOK = os.environ.get("COMIC_LESSONS", os.path.join(ROOT, "LESSONS.md"))
STATUSES = ("待分析", "待并入", "已并入")
FIELDS = [("time", "时间"), ("symptom", "现象"), ("cause", "根因"), ("fix", "改法"), ("rule", "规则"), ("file", "写进")]
HEAD = re.compile(r"^### (L-\d{8}-\d{2}) · (\S+) · (\S+)\s*$")

SECRET_PATTERNS = [
    (re.compile(r"(?i)\b(sk|pk|rk)-[A-Za-z0-9_\-]{12,}"), "[已隐去]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{12,}"), "Bearer [已隐去]"),
    (re.compile(r"(?i)\b(api[_-]?key|token|secret|password|passwd|cookie)\b\s*[:=]\s*\S+"), r"\1=[已隐去]"),
    (re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"), "[已隐去]"),
    (re.compile(r"(/Users/|/home/|C:\\Users\\)[^/\\\s]+"), r"\1[已隐去]"),
]


def scrub(text):
    text = " ".join((text or "").split())
    for pat, rep in SECRET_PATTERNS:
        text = pat.sub(rep, text)
    return text


def read_book():
    if not os.path.exists(BOOK):
        return "# 教训本\n\n", []
    text = open(BOOK, encoding="utf-8").read()
    entries, cur = [], None
    lines = text.split("\n")
    preamble_end = len(lines)
    for i, line in enumerate(lines):
        m = HEAD.match(line)
        if m:
            if cur is None:
                preamble_end = i
            cur = {"id": m.group(1), "area": m.group(2), "status": m.group(3)}
            entries.append(cur)
            continue
        if cur is not None:
            for key, label in FIELDS:
                if line.startswith(f"- {label}："):
                    cur[key] = line[len(f"- {label}："):].strip()
    return "\n".join(lines[:preamble_end]).rstrip() + "\n\n", entries


def write_book(preamble, entries):
    out = [preamble.rstrip(), ""]
    for e in entries:
        out.append(f"### {e['id']} · {e['area']} · {e['status']}")
        for key, label in FIELDS:
            if e.get(key):
                out.append(f"- {label}：{e[key]}")
        out.append("")
    tmp = BOOK + ".tmp"
    open(tmp, "w", encoding="utf-8").write("\n".join(out))
    os.replace(tmp, BOOK)


def new_id(entries):
    day = datetime.date.today().strftime("%Y%m%d")
    n = sum(1 for e in entries if e["id"].startswith(f"L-{day}-")) + 1
    return f"L-{day}-{n:02d}"


def find(entries, lid):
    for e in entries:
        if e["id"] == lid:
            return e
    sys.exit(f"没有这一条：{lid}")


def status_for(e):
    if e.get("cause") and e.get("rule") and e.get("file"):
        return "待并入"
    return "待分析"


def cmd_add(a):
    pre, entries = read_book()
    e = {"id": new_id(entries), "area": a.area, "time": datetime.date.today().isoformat()}
    for key in ("symptom", "cause", "fix", "rule", "file"):
        val = getattr(a, key)
        if val:
            e[key] = scrub(val)
    if not e.get("symptom"):
        sys.exit("至少写 --symptom（看到了什么）。")
    e["status"] = status_for(e)
    entries.append(e)
    write_book(pre, entries)
    print(f"记下 {e['id']}（{e['status']}）。")
    if e["status"] == "待分析":
        print("下一步：找根因，用 update 补上 --cause --rule --file。")
    else:
        print(f"下一步：把规则写进 {e['file']}，重跑出错的那一步，过了就 merge {e['id']}。")


def cmd_update(a):
    pre, entries = read_book()
    e = find(entries, a.id)
    for key in ("symptom", "cause", "fix", "rule", "file", "area"):
        val = getattr(a, key, None)
        if val:
            e[key] = scrub(val) if key != "area" else val
    if e["status"] != "已并入":
        e["status"] = status_for(e)
    write_book(pre, entries)
    print(f"{e['id']} 现在是「{e['status']}」。")


def rule_in_file(e):
    path = os.path.join(ROOT, e.get("file", ""))
    if not e.get("file") or not os.path.exists(path):
        return False, f"目标文件不存在：{e.get('file')}"
    text = open(path, encoding="utf-8").read()
    norm = lambda s: re.sub(r"\s+", "", s)
    return (norm(e["rule"]) in norm(text)), path


def cmd_merge(a):
    pre, entries = read_book()
    e = find(entries, a.id)
    if not (e.get("rule") and e.get("file")):
        sys.exit(f"{e['id']} 还缺规则或目标文件，先 update。")
    ok, where = rule_in_file(e)
    if not ok:
        sys.exit(f"在 {where} 里没找到这条规则的原文：「{e['rule']}」。先把它写进去（可以加例子，规则那句保持原样）。")
    e["status"] = "已并入"
    write_book(pre, entries)
    print(f"{e['id']} 已并入 {e['file']}。")


def cmd_list(a):
    _, entries = read_book()
    for e in entries:
        if a.status and e["status"] != a.status:
            continue
        print(f"{e['id']}  {e['status']}  [{e['area']}]  {e.get('rule') or e.get('symptom', '')}")


def cmd_check(a):
    _, entries = read_book()
    bad = 0
    for e in entries:
        if e["status"] == "已并入":
            ok, where = rule_in_file(e)
            if not ok:
                bad += 1
                print(f"✗ {e['id']} 标了已并入，但 {e.get('file')} 里找不到规则：「{e.get('rule')}」")
        else:
            print(f"… {e['id']} {e['status']}：{e.get('rule') or e.get('symptom', '')}")
    print(f"共 {len(entries)} 条，{sum(e['status'] == '已并入' for e in entries)} 条已并入。")
    sys.exit(1 if bad else 0)


def cmd_run(a):
    cmd = a.cmd[1:] if a.cmd and a.cmd[0] == "--" else a.cmd
    if not cmd:
        sys.exit("用法：lessons.py run -- <命令>")
    p = subprocess.run(cmd, capture_output=True, text=True)
    sys.stdout.write(p.stdout)
    sys.stderr.write(p.stderr)
    if p.returncode == 0:
        return
    tail = "\n".join((p.stderr or p.stdout).strip().splitlines()[-6:])
    pre, entries = read_book()
    e = {"id": new_id(entries), "area": a.area, "status": "待分析", "time": datetime.date.today().isoformat(),
         "symptom": scrub(f"`{' '.join(os.path.basename(c) if os.sep in c else c for c in cmd)}` 退出码 {p.returncode}：{tail}")}
    entries.append(e)
    write_book(pre, entries)
    print(f"\n命令失败，已记 {e['id']}（待分析）。修好后用 update 补根因和规则，写回技能，再 merge。", file=sys.stderr)
    sys.exit(p.returncode)


def main():
    ap = argparse.ArgumentParser(description="出错后把教训写回技能")
    sub = ap.add_subparsers(dest="op", required=True)
    for name in ("add", "update"):
        s = sub.add_parser(name)
        if name == "update":
            s.add_argument("id")
            s.add_argument("--area")
        else:
            s.add_argument("--area", required=True, help="哪一步：adapt/characters/storyboard/prompts/images/page/compose/review/scripts")
        for key in ("symptom", "cause", "fix", "rule", "file"):
            s.add_argument("--" + key)
    s = sub.add_parser("merge"); s.add_argument("id")
    s = sub.add_parser("list"); s.add_argument("--status", choices=STATUSES)
    sub.add_parser("check")
    s = sub.add_parser("run"); s.add_argument("--area", default="scripts"); s.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    {"add": cmd_add, "update": cmd_update, "merge": cmd_merge, "list": cmd_list,
     "check": cmd_check, "run": cmd_run}[a.op](a)


if __name__ == "__main__":
    main()

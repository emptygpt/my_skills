#!/usr/bin/env python3
"""小说系统 · 书项目初始化（Windows / macOS / Linux 通用，只需 Python 3.9+）

$S 是本技能文件夹（skills/novel-system）：

  python $S/scripts/setup.py doctor                检查运行环境和 oh-story 装没装
  python $S/scripts/setup.py install-oh-story      用 npx 从上游装最新 oh-story（需要 Node.js 和网络）
  python $S/scripts/setup.py new <书项目目录>       新建一个书项目（扩展层、模板、git）
  python $S/scripts/setup.py update <书项目目录>    刷新书项目里的扩展层（不动正文和账本）
  python $S/scripts/setup.py test                  运行扩展层单元测试
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
PKG = SCRIPTS.parent                      # 技能根目录：SKILL.md、references/、templates/、scripts/
OH_STORY_REPO = "zenstory-ai/oh-story-claudecode"
SKILL_NAME = "novel-system"
TOOLS = ("ledger.py", "revision.py", "test_tools.py")   # 复制进书项目 tools/ 的脚本
MARK_BEGIN, MARK_END = "<!-- novel-system:begin -->", "<!-- novel-system:end -->"
GITIGNORE = """# 小说系统：原文只放本地，不进 git
原文/
拆文库/*/原文/
*.tmp
__pycache__/
.DS_Store
"""


def _utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def version_of(cmd: list[str]) -> str | None:
    exe = shutil.which(cmd[0])
    if not exe:
        return None
    try:
        out = subprocess.run([exe] + cmd[1:], capture_output=True, text=True, timeout=20,
                             encoding="utf-8", errors="replace")
        return (out.stdout or out.stderr).strip().splitlines()[0] if (out.stdout or out.stderr) else "已安装"
    except (OSError, subprocess.SubprocessError):
        return "已安装（版本未知）"


def major(v: str | None) -> int:
    m = re.search(r"(\d+)", v or "")
    return int(m.group(1)) if m else 0


# ---------------------------------------------------------------- doctor

def cmd_doctor(_args) -> int:
    ok = True
    py = sys.version.split()[0]
    print(f"[{'OK' if sys.version_info >= (3, 9) else '缺'}] Python {py}（需要 3.9+）")
    ok &= sys.version_info >= (3, 9)

    checks = [
        ("git", ["git", "--version"], True, "https://git-scm.com/downloads", None),
        ("Node.js", ["node", "--version"], True, "https://nodejs.org （oh-story 的检查脚本需要，建议 20+）", 18),
        ("Claude Code", ["claude", "--version"], True, "npm install -g @anthropic-ai/claude-code", None),
        ("npx", ["npx", "--version"], False, "随 Node.js 一起安装；只在 --online 安装时需要", None),
    ]
    for name, cmd, required, hint, min_major in checks:
        v = version_of(cmd)
        good = v is not None and (min_major is None or major(v) >= min_major)
        tag = "OK" if good else ("缺" if required else "可选")
        print(f"[{tag}] {name}：{v or '未找到'}" + ("" if good else f"  → {hint}"))
        if required and not good:
            ok = False

    roots = [Path.home() / ".claude" / "skills", Path.home() / ".agents" / "skills",
             Path.cwd() / ".claude" / "skills", Path.cwd() / ".agents" / "skills"]
    have = sorted({d.name for r in roots if r.exists() for d in r.glob("story*") if (d / "SKILL.md").exists()})
    print(f"[{'OK' if have else '待装'}] oh-story 技能包：" + (f"已装 {len(have)} 个" if have else
          f"未找到 → npx skills add {OH_STORY_REPO} -y -g（或 python setup.py install-oh-story）；不装也能用本技能的轻量流程"))

    if shutil.which("git"):
        name = subprocess.run(["git", "config", "--global", "user.name"], capture_output=True, text=True).stdout.strip()
        print(f"[{'OK' if name else '提醒'}] git 用户名：{name or '未设置 → git config --global user.name 你的名字'}")
    print("\n环境可用" if ok else "\n有必需项缺失，装好后再运行一次 doctor")
    return 0 if ok else 1


# ---------------------------------------------------------------- install oh-story

def cmd_install(args) -> int:
    """oh-story 是开源项目（MIT），从上游装最新版，不在本仓库里放副本。"""
    npx = shutil.which("npx")
    if not npx:
        print("找不到 npx，请先安装 Node.js（https://nodejs.org），再运行：")
        print(f"  npx skills add {OH_STORY_REPO} -y -g")
        return 1
    cmd = [npx, "skills", "add", OH_STORY_REPO, "-y"] + ([] if args.local else ["-g"])
    print("运行：" + " ".join(cmd))
    return subprocess.call(cmd)


# ---------------------------------------------------------------- new / update

def copy_tree_files(src: Path, dst: Path, overwrite: bool) -> list[Path]:
    written = []
    for f in sorted(src.rglob("*")):
        if f.is_dir() or "__pycache__" in f.parts:
            continue
        target = dst / f.relative_to(src)
        if target.exists() and not overwrite:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, target)
        written.append(target)
    return written


def merge_claude_md(book: Path) -> None:
    block = (PKG / "templates" / "book" / "CLAUDE.md").read_text(encoding="utf-8")
    ours = block[block.index(MARK_BEGIN): block.index(MARK_END) + len(MARK_END)]
    target = book / "CLAUDE.md"
    if not target.exists():
        target.write_text(block, encoding="utf-8")
        return
    text = target.read_text(encoding="utf-8")
    if MARK_BEGIN in text and MARK_END in text:
        start, end = text.index(MARK_BEGIN), text.index(MARK_END) + len(MARK_END)
        text = text[:start] + ours + text[end:]
    else:
        text = text.rstrip() + "\n\n" + ours + "\n"
    target.write_text(text, encoding="utf-8")


def install_layer(book: Path, overwrite_owned: bool) -> None:
    """扩展层：工具和本技能的副本。这些文件归本技能所有，update 时覆盖。"""
    for name in TOOLS:
        target = book / "tools" / name
        if target.exists() and not overwrite_owned:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SCRIPTS / name, target)
    skill_copy = book / ".claude" / "skills" / SKILL_NAME
    for sub in ("SKILL.md", "references", "templates", "scripts"):
        src = PKG / sub
        if src.is_file():
            if overwrite_owned or not (skill_copy / sub).exists():
                skill_copy.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, skill_copy / sub)
        elif src.is_dir():
            copy_tree_files(src, skill_copy / sub, overwrite_owned)
    # 模板里的 .md 是参考模板，属于本包；账本 JSON 属于这本书，永不覆盖
    for f in (PKG / "templates" / "book" / "扩展").iterdir():
        target = book / "扩展" / f.name
        is_book_data = f.suffix == ".json"
        if target.exists() and (is_book_data or not overwrite_owned):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, target)
    merge_claude_md(book)


def git(book: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=book, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def cmd_new(args) -> int:
    book = Path(args.path).expanduser().resolve()
    if book.exists() and any(book.iterdir()) and not args.force:
        print(f"{book} 已存在且不为空。要把扩展层加进已有项目，用 python setup.py update {args.path}")
        return 1
    book.mkdir(parents=True, exist_ok=True)
    install_layer(book, overwrite_owned=False)
    (book / "原文").mkdir(exist_ok=True)
    (book / "原文" / "说明.txt").write_text(
        "这里放拆书用的小说原文 TXT（UTF-8）。本目录已被 .gitignore 排除，不会进 git。\n", encoding="utf-8")
    gi = book / ".gitignore"
    if not gi.exists():
        gi.write_text(GITIGNORE, encoding="utf-8")
    (book / "扩展" / "套话清单.md").exists() or (book / "扩展" / "套话清单.md").write_text(
        "# 套话清单\n\n作者确认过、写正文时要避开的片段。由 `python tools/revision.py phrases` 产生候选。\n\n", encoding="utf-8")

    if shutil.which("git"):
        if not (book / ".git").exists():
            git(book, "init")
        git(book, "add", "-A")
        r = git(book, "commit", "-m", "初始化书项目（小说系统）")
        if r.returncode != 0:
            print("git 已初始化，但首次提交失败（多半是没设置 git 用户名和邮箱）：")
            print("  git config --global user.name 你的名字")
            print("  git config --global user.email 你的邮箱")
            print(f"  然后在 {book} 里运行：git add -A && git commit -m 初始化")
    else:
        print("没有找到 git，跳过版本管理。建议安装 git，每章入账后提交一次。")

    print(f"\n书项目已创建：{book}\n")
    print("接下来：")
    print(f"  1. cd \"{book}\"")
    print("  2. claude                         # 打开 Claude Code")
    print("  3. /story-setup                   # 装了 oh-story 时：部署它的 hooks 和 agents，完成后新开会话")
    print("  4. 立项：说「开一本长篇」（oh-story）或按 novel-system 的轻量流程先定题材、金手指和第一卷")
    print("  5. 账本工具自检：python tools/ledger.py check")
    return 0


def cmd_update(args) -> int:
    book = Path(args.path).expanduser().resolve()
    if not book.exists():
        print(f"找不到 {book}")
        return 1
    install_layer(book, overwrite_owned=True)
    print(f"已刷新扩展层：tools/、.claude/skills/{SKILL_NAME}/、扩展/*.md、CLAUDE.md 中的小说系统段落")
    print("账本（扩展/*.json）、正文、大纲、修改库都没有动。")
    return 0


def cmd_test(_args) -> int:
    return subprocess.call([sys.executable, str(SCRIPTS / "test_tools.py")])


def main(argv: list[str] | None = None) -> int:
    _utf8_stdout()
    p = argparse.ArgumentParser(description="小说系统 · 本地初始化", formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog=__doc__)
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("doctor", help="检查运行环境").set_defaults(func=cmd_doctor)
    i = sub.add_parser("install-oh-story", help="用 npx 从上游安装 oh-story 技能包")
    i.add_argument("--local", action="store_true", help="装到当前目录，而不是用户级（不加 -g）")
    i.add_argument("--online", action="store_true", help=argparse.SUPPRESS)  # 旧参数，保留兼容
    i.set_defaults(func=cmd_install)
    n = sub.add_parser("new", help="新建书项目")
    n.add_argument("path")
    n.add_argument("--force", action="store_true", help="目标目录非空也继续（不覆盖已有文件）")
    n.set_defaults(func=cmd_new)
    u = sub.add_parser("update", help="刷新书项目里的扩展层")
    u.add_argument("path")
    u.set_defaults(func=cmd_update)
    sub.add_parser("test", help="运行单元测试").set_defaults(func=cmd_test)
    args = p.parse_args(argv)
    if not args.cmd:
        p.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

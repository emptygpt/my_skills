#!/usr/bin/env python3
"""可选的 Claude Code 钩子：本技能的脚本跑失败时，自动记一条「待分析」，并提醒 Claude 按 SKILL.md 收尾。

在项目的 .claude/settings.json 里加（路径换成你的技能目录）：

{
  "hooks": {
    "PostToolUseFailure": [
      {"matcher": "Bash",
       "hooks": [{"type": "command",
                  "command": "python3 ~/.claude/skills/comic-system/scripts/hooks/on_tool_failure.py"}]}
    ]
  }
}

钩子从标准输入拿到这次工具调用的 JSON（tool_input.command 是那条命令）。
命令里没有本技能的脚本名时什么也不做；有的话记一条，然后以退出码 2 把提醒写到 stderr，Claude 会看到。
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import lessons  # noqa: E402

OURS = ("build_prompts.py", "build_chapter.py", "compose.py", "compose_page.py", "review_check.py",
        "gen_images.py", "anatomy_sheet.py")


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    cmd = ((payload.get("tool_input") or {}).get("command") or "")
    hit = next((s for s in OURS if s in cmd), None)
    if not hit:
        return 0
    err = payload.get("error") or payload.get("tool_response") or ""
    if not isinstance(err, str):
        err = json.dumps(err, ensure_ascii=False)
    tail = " ".join(err.strip().splitlines()[-6:])[:600]
    pre, entries = lessons.read_book()
    e = {"id": lessons.new_id(entries), "area": "scripts", "status": "待分析",
         "time": __import__("datetime").date.today().isoformat(),
         "symptom": lessons.scrub(f"{hit} 运行失败：{tail}")}
    entries.append(e)
    lessons.write_book(pre, entries)
    print(f"{hit} 失败，已在 LESSONS.md 记 {e['id']}（待分析）。修好后按 comic-system 的 SKILL.md"
          f"「出错后：更新技能」补根因和规则、写回技能，再 lessons.py merge {e['id']}。", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())

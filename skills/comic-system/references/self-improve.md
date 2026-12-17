# 出错后更新技能：怎么做、为什么这样做

这个技能是一步步踩坑改出来的（「then 会画成连环条」「GPT Image 不看负向词」「超时也扣钱」都是实测教训）。这份说明把「踩坑 → 写回技能」变成固定动作，不靠记性。

## 循环

```
出错 / 用户指出问题
   ↓  lessons.py add（或 lessons.py run / 钩子自动记「待分析」）
找根因，推到「这一类错」
   ↓  lessons.py update 补 根因 + 规则 + 写进哪个文件
改技能：references/*.md 加一句规则，或改脚本（默认值、自动加的句子、review_check 检查项）
   ↓
重跑出错的那一步，确认过了
   ↓  lessons.py merge（会检查规则原文真的在目标文件里）
同类错第二次出现 → 加进 review.md 必查项 / review_check.py
```

## 写规则的要求
- **一句话、可执行**：「一格只写一个瞬间」，不要「注意提示词质量」。
- **防一类，不防一个**：问「同样的原因还会在哪儿出错」。例：痣画反了 → 规则管的是「所有不对称特征」。
- **带原因和例子**：规则后面跟「因为……（实测：……）」，下一个读的人才知道什么时候可以例外。
- **能用代码防住就改代码**：自动加进提示词的句子、默认参数、评审脚本里的检查，比文档里的一句话可靠。
- **不打架**：新规则和旧规则冲突时改写旧的，在旧规则处注明日期。
- **不删历史**：LESSONS.md 只追加和改状态；规则文件里过时的规则改写，不悄悄删。

## 不做什么
- 不把 key、账号、邮箱、本机路径写进 LESSONS.md（`lessons.py` 会把常见格式换成 [已隐去]，但写之前自己也看一眼）。
- 不改用户的作品文件（剧本、分镜、图）来「修技能」；技能文件和作品文件分开。
- 会花钱的重做（重新出图）先问用户。
- 一次只并入核实过的教训：没重跑验证的条目停在「待并入」。

## 为什么是这个设计（参考了谁）
- **Reflexion**（Shinn 等，NeurIPS 2023）：智能体把失败的反馈写成文字反思，存进记忆，下一次尝试先读。对应这里的 LESSONS.md 和「开工前先看待处理条目」。https://arxiv.org/abs/2303.11366
- **Voyager**（Wang 等，2023）：可执行技能库，用环境反馈、执行报错和自我验证迭代改进技能。对应「改技能后重跑验证再 merge」和「能用代码防住就改代码」。https://arxiv.org/abs/2305.16291
- **claude-reflect**（Claude Code 技能）：先自动捕获纠正到队列，再由人确认写进 CLAUDE.md 或技能文件。对应「待分析 / 待并入」两段式和人看 git diff。https://github.com/BayramAnnakov/claude-reflect
- **self-improvement 技能**（pskoett 等，skills.sh 上的一类社区技能）：把错误、纠正、知识缺口记到 `.learnings/`，重要的升级进项目记忆。对应「第二次出现就升级成必查项」。https://skills.sh/pskoett/pskoett-ai-skills/self-improvement
- **Compound engineering**（Every）：每个 bug 的修复都要防住整类错误，并把经验写进 CLAUDE.md 这类每次都读的文件。对应「防一类，不防一个」。https://every.to/source-code/my-ai-had-already-fixed-the-code-before-i-saw-it
- **Claude Code hooks**：`PostToolUseFailure` 钩子在工具调用失败后运行，退出码 2 时 Claude 能看到 stderr。对应可选的 `scripts/hooks/on_tool_failure.py`。https://code.claude.com/docs/en/hooks

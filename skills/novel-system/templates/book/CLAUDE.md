# 本书项目说明（小说系统）

<!-- novel-system:begin -->
这是一个用 novel-system 搭建的长篇写作项目。

- 主流程用 oh-story（装了的话）：开书、细纲、正文、入账用 `/story-long-write`，审稿用 `/story-review`，去 AI 味用 `/story-deslop`，拆书用 `/story-long-analyze`。没装 oh-story 时按 novel-system 的轻量流程写。
- 本项目有设定流扩展层，规则见 `.claude/skills/novel-system/SKILL.md`。写细纲、写正文、入账、记录作者修改时都按它的流程走；账本只用 `tools/ledger.py` 改。
- 一章交稿前按 `references/acceptance.md` 验收：数字数、对日期和账本、空白读者冷读。
- 要把某章做成漫画：用 novel-to-comic 技能（`novel2comic.py pack`），不要手抄正文。
- 每章入账后 git commit 一次。不要把 `原文/` 和 `拆文库/*/原文/` 提交进 git。
<!-- novel-system:end -->

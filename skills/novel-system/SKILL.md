---
name: novel-system
description: 长篇网文写作系统：在开源 oh-story 主流程上加一层设定流扩展（金手指账本、人物已知事实、计谋设计、节拍合同、作者修改采集），外加拆书章节卡、章任务包和空白读者盲评验收。没装 oh-story 也能按轻量流程用。用户说「开一本书」「写第N章」「金手指还剩几次」「信息差」「别让对手降智」「拆书」「做章节卡」「出任务包」「盲评」「修改率」，或要把小说交给漫画流程时用。
---

# 小说系统（novel-system）

一章的生产线：**任务包 → 细纲和节拍合同 → 正文 → 验收 → 入账**。账本和已知事实只用脚本改，保证几百章以后金手指次数、谁知道什么都还对得上。每章出一张「章节卡」，它既是拆书数据，也是交给漫画流程（`novel-to-comic`）的交接件。

下面的 `$S` 是本技能文件夹的路径。书项目里的命令都在**书项目根目录**运行。

## 先装什么

- Python 3.9+、git。
- oh-story（可选，推荐）：开源网文工具箱，MIT 许可，从上游装最新版：
  ```bash
  npx skills add zenstory-ai/oh-story-claudecode -y -g
  ```
  它负责开书、细纲、正文、追踪入账、审稿、去 AI 味。本技能不替代它，只在它的流程上加工序。没装时按下面的「轻量流程」走，效果差一些但能用。
- 建书项目：`python3 $S/scripts/setup.py new <书目录>`（建账本、模板、`tools/`，并 git init）；已有项目加扩展层用 `update`；`doctor` 查环境；`test` 跑工具自检。

## 书项目结构

和 oh-story 一致（`设定/角色/<名字>.md`、`大纲/`、`正文/第NNN章_章名.md`、`追踪/`），本技能另加：

```
扩展/金手指账本.json      只用 tools/ledger.py 改
扩展/人物已知事实.json    只能追加
扩展/计谋设计模板.md、节拍合同模板.md、套话清单.md
大纲/计谋_第NNN章.md、大纲/合同_第NNN章.md
拆书/<书名>/cards/NNNN.json   章节卡（自己的书也存一份，给漫画用）
修改库/                    revision.py 存的原稿和修改记录
设定/写作规则.md           作者陆续确认的规则，按日期一行，新的压旧的
```

## 一章的完整流程

| 步 | 做什么 | 命令 / 说明 |
|---|---|---|
| 1 读账 | 看金手指次数、资源、该不该体现金手指 | `python tools/ledger.py show`；`python tools/ledger.py check --current-chapter N` |
| 2 任务包 | 把本章要写的事、人物、日期、钩子、禁区写成一份 | `references/task-pack.md` |
| 3 计谋设计 | 本章有冲突或智斗时写 `大纲/计谋_第NNN章.md` | 信息差必须用 `ledger.py gap` 生成，不凭印象 |
| 4 细纲 + 节拍合同 | 写 `大纲/合同_第NNN章.md`：每拍前置条件、应变化、禁止变化、读者情绪 | 有 oh-story 用 `/story-long-write` 的细纲步骤 |
| 5 正文 | 按任务包和合同写 | 有 oh-story 用它写并跑 `chapter check` |
| 6 存原稿 | 交给作者前存一份 | `python tools/revision.py snapshot 正文/第NNN章_*.md` |
| 7 验收 | 数字数 → 对日期、账本、合同 → 空白读者冷读 | `references/acceptance.md` |
| 8 作者修改 | 作者改稿；改完问一句原因和耗时 | `python tools/revision.py record 正文/第NNN章_*.md --reason ... --tag ... --minutes ...` |
| 9 入账 | 金手指使用、资源变化、新事实写进账本；oh-story 的 `chapter commit` | `ledger.py use`、`ledger.py fact add / learn`，最后 `ledger.py check` |
| 10 章节卡 | 按拆书格式给本章做一张卡 | `references/chaishu.md` 模式一，存 `拆书/<书名>/cards/NNNN.json` |
| 11 提交 | `git add -A && git commit -m "第NNN章 入账"` | |

轻量流程（没装 oh-story）：第 4 步只写节拍合同，第 5 步直接按任务包写进 `正文/第NNN章_章名.md`，第 9 步只记本技能的账本。其他步骤不变。

## 硬规则

1. **金手指账本只用工具改。** 不手编辑 `usage_log`，不改已锁定的规则。要改规则先告诉作者，由作者决定是否 `lock --force --reason`。
2. **已知事实只追加。** 写错了就追加一条修正，不删不改。
3. **角色只能用他此时知道的信息。** 写对话和决策前用 `ledger.py knows --who 角色 --at N` 查。读者也是一个 who。
4. **不靠对手降智。** 计谋设计第 5 节四个自检，任何一项为「是」就重新设计。
5. **原稿必须先存。** 没 snapshot 就交稿，作者的修改数据就丢了。
6. **金手指要有存在感。** `check --current-chapter N` 提示太久没体现时，下一章安排一次（使用或反馈都算，反馈用 `ledger.py use --feedback`）。
7. **新规则压旧规则。** 作者确认的写法写进 `设定/写作规则.md`（日期 + 一句话），和旧设定冲突时按新的；已通过的新稿优先于冲突的旧细纲。

## 作者问「能不能全自动了」

运行 `python tools/revision.py stats --window 20 --threshold 0.05`，如实汇报：连续多少章修改率低于阈值、最常见的问题标签、两两偏好有多少条。提醒：修改率下降也可能只是作者读累了；切全自动前还要空白读者盲评稳定达标。

每写完 10 章跑一次 `python tools/revision.py phrases`，把作者反复删掉的片段拿给作者确认，确认的追加进 `扩展/套话清单.md`，写正文时避开。

## 交给漫画

小说章节验收通过后，用 `novel-to-comic` 技能把它交给 `comic-system`：
`python3 <novel-to-comic>/scripts/novel2comic.py pack <书目录> --chapter N --out <漫画目录>`。
它会带上正文、出场人物的外貌设定、读者此时知道什么、金手指规则和本章的章节卡。所以第 10 步的章节卡要认真做：漫画分镜的节拍、高潮和章尾钩子都从它来。

## 参考

- `references/task-pack.md`：章任务包模板。
- `references/acceptance.md`：验收顺序和空白读者盲评（读者画像、提示词、输出格式、门槛）。
- `references/chaishu.md`：拆书——章节卡、十章汇总、全书规则卡。
- `templates/`：书项目模板、追读日志、章节卡字段表（`chapter-card.fields.json`）。

---
name: novel-to-comic
description: 从一个点子到小说再到漫画的整条流程：用 novel-system（配合 oh-story）立项、写章、验收，再用 comic-system 改编成漫画，中间用 novel2comic.py 打包交接、出图前检查、发布前检查。用户说「从头做一本小说再画成漫画」「把我写好的第 N 章做成漫画」「小说改了，漫画要跟着改吗」「这一话能发了吗」「看看漫画做到哪了」时用。只写小说用 novel-system，只画漫画用 comic-system。
---

# 小说 → 漫画

三个技能各管一段，这个技能管怎么接：

| 段 | 谁管 | 产出 |
|---|---|---|
| 立项、写章、验收 | novel-system（底层用 oh-story） | 书目录：`设定/ 大纲/ 正文/ 追踪/ 扩展/`，每章一张章节卡 |
| 交接 | 本技能 `scripts/novel2comic.py` | 漫画目录：`characters.yaml`，`chNN/source.md card.json context.md handoff.json` |
| 改编、出图、排版、评审 | comic-system | `chNN/chapter.json`，提示词，图，整页 |

三个技能放在同一个 skills 目录下（`npx skills add` 默认就是）。下面 `$N` 是本技能目录，`$C` 是 comic-system 目录，`$V` 是 novel-system 目录。

## 交接只认三样东西
1. **正文**：书里那一章的文件，打包时记下指纹。正文改了，漫画这边的检查会报「过期」。
2. **章节卡**：novel-system 第 10 步写的 `拆书/<书名>/cards/NNNN.json`（格式见 `$V/references/chaishu.md`）。漫画的节拍、钩子、爽点从它来，不从漫画这边重新拆。
3. **设定和追踪**：`设定/角色/<名>.md`、`追踪/`、`扩展/人物已知事实.json`、`扩展/金手指账本.json`。打包时摘出外貌、当前状态、读者此时知道什么，写进 `context.md`。

漫画这边只读书，不改书。书改了就重新打包；漫画发现故事问题，回到书里改（见 references/feedback.md）。

## 整条流程

### 0. 立项（只做一次）
- 有点子没书：`python3 $V/scripts/setup.py new <书目录>`，再按 oh-story 的 `story-long-plan`（长篇）或 `story-short-write`（短篇）立项；没装 oh-story 就按 `$V/SKILL.md` 的轻量流程。
- **立项时就为漫画想好**：主要角色的外貌写进 `设定/角色/<名>.md`，要具体到能画（发型、脸上标记、衣服、标志物），两个角色别长得像；金手指的规则写成画得出来的样子（发光、出字、换颜色），不要只有心理活动。这两样之后直接进角色卡和分镜。
- 定目标平台和分级（全年龄 / 青少年 / 成人）、授权（自己的书写 own）。见 references/rating.md。

### 1. 写章并验收（每章）
按 `$V/SKILL.md` 的 11 步走：细纲和节拍合同 → 正文 → 验收 → 作者修改 → 入账 → **章节卡**。没过验收的章不改编，免得画完又改。

### 2. 打包
```bash
python3 $N/scripts/novel2comic.py scan <书目录>                    # 看章号对不对
python3 $N/scripts/novel2comic.py pack <书目录> --chapter 3 --out <漫画目录> --rights own --rating all-ages --accepted
```
两章并成一话写 `--chapter 3-4`。打包做的事和不做的事见 references/handoff.md。重复打包是安全的：只刷新 source/context/handoff，card.json、chapter.json、图、页从不覆盖；正文变了留 `source.diff`。

### 3. 角色卡（整本书只做一次，新人出场时补）
打包会把新出场的人物以空卡追加进 `<漫画目录>/characters.yaml`（`anchor_en` 为空）。按 `$C/references/characters.md`，从 `context.md` 的外貌摘录写 `anchor_zh/anchor_en/must_have/forbidden`，主角出三视图定稿。卡里的 `source_sha` 记的是写卡时设定文件的指纹，设定改了检查会提醒你核对。

### 4. 分镜和出图（comic-system 第 1–5.5 步）
- 读 `chNN/context.md`，节拍取自 `card.json`，台词取自 `source.md` 原句。
- 直接写 `chNN/chapter.json`（漫画）；每格加 `"beat": N` 对应章节卡第几拍。章节卡里类型是冲突、转折、爽点兑现、信息揭示、战斗、钩子的拍，每拍至少一格；最后一格落在章尾钩子那一拍。
- 出图前：
  ```bash
  python3 $N/scripts/novel2comic.py check <漫画目录> --chapter 3      # 有 ✗ 就先改
  python3 $C/scripts/build_chapter.py <漫画目录>/ch03/chapter.json
  python3 $C/scripts/compose_page.py <漫画目录>/ch03/pages/p01.json   # 没图时画占位格，可以先排版
  ```
- 付费出图先跟用户确认张数和总价。

### 5. 评审和回流
comic-system 第 7 步评审，再加空白读者检查（只给成页，不给小说）。看不懂的地方按 references/feedback.md 分流：画的问题在漫画这边改；故事本身没交代清楚的，回书里改正文或设定，重新打包。

### 6. 发布前
```bash
python3 $N/scripts/novel2comic.py check <漫画目录> --chapter 3 --stage publish
python3 $N/scripts/novel2comic.py status <漫画目录>
```
publish 阶段：授权必须是 own 或 licensed，分级风险必须清零，正文不能过期。再过 `$C/references/review.md` 的「发布前」（AI 标注、来源、分级）。

## 规矩
- 一个事实只有一个出处：故事在书里，长相在 characters.yaml，画风在 `$C/references/style-guide.md`。漫画目录里不另起一份设定。
- 读者此时还不该知道的事（`扩展/人物已知事实.json` 里读者还没知道的作者真相），画面、旁白、气泡都不能露。check 会查气泡和提示词里有没有原句。
- 分级初筛是关键词，只提醒，不代替人看；成人伤害未成年在任何分级都不画。
- 每个技能单独也能用：没有书项目就直接用 comic-system；只写小说就只用 novel-system。
- 这条流程里出的错，记到出错那一段的技能里（comic-system 用 `$C/scripts/lessons.py`，小说那边写进书的 `设定/写作规则.md`）。

## 样例
`examples/灯笼铺/`：一本两章的原创小书（oh-story 目录结构，带设定、追踪、账本、章节卡）。从头跑一遍：
```bash
python3 $N/scripts/novel2comic.py scan $N/examples/灯笼铺
python3 $N/scripts/novel2comic.py pack $N/examples/灯笼铺 --chapter 1 --out /tmp/灯笼铺漫画 --rights own --accepted
```

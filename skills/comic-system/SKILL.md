---
name: comic-system
description: 把网文/小说做成国风淡彩漫画或动态漫的整套流程和命令行工具：改编剧本、角色卡、分镜、生图提示词、批量出图、漫画分页排版、字幕视频合成、评审打分和重做清单。用户说「把这本小说做成漫画/动态漫」「跑一集」「出图」「排版」「评审这一集」「这格画错了」时用。出错或被用户指出问题时，按本文件最后一节把教训写回技能。
---

# 漫画创作系统

一集的每一步都有一份说明（`references/`）和一个脚本（`scripts/`）。先读这里定顺序，做到哪一步再读那一步的说明。

**开工前先看 `LESSONS.md` 里「待分析」「待并入」的条目**，上次没收尾的教训先处理掉，别重复踩。

## 一集的流水线

| 步 | 读哪份说明 | 输入 | 产出（放在 `<集目录>/`） | 关卡 |
|---|---|---|---|---|
| 1 | references/adapt.md | 小说章节原文 | `script.md`（8–12 个节拍） | 每拍能一句话说清「谁、做了什么、观众该什么感觉」 |
| 2 | references/characters.md | script.md + 原文 | `characters.yaml`（锚定短语、must_have、参考图、种子） | 主角三视图定稿后才往下走 |
| 3 | references/storyboard.md | script.md + characters.yaml | `storyboard.json`（每格镜头、动作、字幕、时长） | 第一格是远景；字幕每行 ≤14 字 |
| 4 | references/prompts.md | storyboard.json | `prompts.json / prompts.md`（`scripts/build_prompts.py`） | 锚定短语原样进提示词 |
| 5 | references/prompts.md | prompts.json | `panels/P01.png …`（手动出图，或 `scripts/gen_images.py`） | 每格出 2–4 张挑 1 张 |
| 5.5 | references/page.md | storyboard 或 chapter.json + 每格图 | 整页漫画 jpg（`scripts/build_chapter.py` + `scripts/compose_page.py`） | 盖住文字也能读懂每格 |
| 6 | references/compose.md | storyboard.json + panels/ | `output/`（字幕帧、条漫、video.mp4）（`scripts/compose.py`） | 带 AI 标注 |
| 7 | references/review.md | 全部 | `review_auto.md` + `review.md`（打分 + 重做清单） | 总分 ≥80 且无红线才发布 |
| 8 | 重做 | review.md 的重做清单 | 回到第 4 或第 5 步，只重做被点名的格子 | 最多 2 轮，还不过就改分镜 |

从自己写的小说开始（novel-system 的书项目）：先用 `novel-to-comic` 打包，第 1 步的输入就是 `chNN/source.md + card.json + context.md`，见 references/adapt.md。

画风：`references/style-guide.md`。模板：`templates/`。样例：`examples/episode/`（动态漫一集）和 `examples/chapter/`（漫画一章一页）。

## 规矩
- 出图后、排版前：references/review.md 的「人体结构检查」；排版后、发出前：「空白读者检查」。两项都过了才发。
- 画风只有一个出处：`references/style-guide.md`。不要在单格提示词里临时加风格词。
- 角色只有一个出处：`characters.yaml`。改角色先改卡，再重跑第 4 步。
- 每次重做都在 review.md 里记一行：哪格、为什么、改了什么。
- 发布前过一遍 references/review.md 的「发布前」：AI 标注、原著来源、改编授权、内容分级。
- 花钱的步骤（付费出图、重出图）先跟用户确认数量和总价。

## 命令
需要 Python 3.9+、`pip install pillow pyyaml numpy`、ffmpeg（只有出视频要）、一款中文字体（自动找常见路径，找不到就设环境变量 `COMIC_FONT`）。下面的 `$S` 是本技能文件夹的路径。

动态漫一集（16:9 视频）：
```bash
cd <集目录>
python3 $S/scripts/build_prompts.py storyboard.json      # 出提示词
python3 $S/scripts/gen_images.py prompts.json            # 可选：用 OpenAI 兼容接口出图，要先设 IMG_API_KEY / IMG_BASE_URL
python3 $S/scripts/compose.py storyboard.json            # 合成，没出图的格子用占位图
python3 $S/scripts/review_check.py storyboard.json       # 机器评审
```

漫画一章（竖版页）：
```bash
python3 $S/scripts/build_chapter.py ch01/chapter.json    # 每格提示词 + pages/pNN.json 排版
python3 $S/scripts/gen_images.py ch01/prompts.json       # 可选：出图到 ch01/img/
python3 $S/scripts/compose_page.py ch01/pages/p01.json   # 出整页
python3 $S/scripts/anatomy_sheet.py 1                    # 人体结构复查拼图（在放 chNN/ 的目录里跑）
```

## 出错后：更新技能（自我改进）

出错不只是修好这一次，而是把教训写回这个技能，下次自动避开。详细做法和依据见 `references/self-improve.md`，要点：

1. **什么算出错**：脚本报错或非零退出；出图被拒、超时、扣费没出图；评审出红线；同一格第二次重做；**用户指出的问题**（「这不像漫画」「这符合人体吗」）。
2. **当场记一条**：
   ```bash
   python3 $S/scripts/lessons.py add --area prompts \
     --symptom "看到了什么" --cause "为什么会这样" --fix "这次怎么修的" \
     --rule "以后要守的一句话" --file references/prompts.md
   ```
   命令失败时也可以用 `python3 $S/scripts/lessons.py run -- <原命令>` 跑，失败会自动记一条「待分析」。
3. **找根因，往上推一层**：问「这是哪一类错」，规则要防住整类，不只是这一格。
4. **改技能**：把规则写进对应的 `references/*.md`（或脚本：能用代码防住的优先改代码，比如默认值、自动加的句子、`review_check.py` 里加一项检查）。写法：一句规则 + 为什么 + 一个例子，标日期；和旧规则冲突就改写旧的，不要两条打架。
5. **验证**：重跑出错的那一步，过了再 `python3 $S/scripts/lessons.py merge <编号>`；它会检查规则文字真的写进了目标文件。
6. **升级**：同一类错第二次出现，加进 references/review.md 的「必查项」，能机器查的加进 `review_check.py`。
7. **边界**：只改本技能文件夹里的文件；不把 key、账号、个人信息写进 LESSONS.md；会花钱的重做先问用户。技能在 git 里时，改完把 `git diff` 给用户看。

随时可以 `python3 $S/scripts/lessons.py check` 查一遍：有没有没收尾的条目、已并入的规则还在不在文件里。

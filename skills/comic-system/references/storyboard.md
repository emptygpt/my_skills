# 分镜

## 每格字段（schema 见 `templates/storyboard.schema.json`）
`id, beat, shot, camera, setting, characters, background_characters?, detail?, action, action_en, mood, props, subtitle[], duration_s, source_quote, color_accent?, ui_overlay?`

- `shot` 只用这几个：远景 / 全景 / 中景 / 中景仰拍 / 近景 / 过肩近景 / 特写 / 大特写（提示词工具认得）。
- `camera`：缓推 / 缓拉 / 横移 / 固定 / 固定后快速下摇（合成工具按它做推拉）。
- `action` 写画面里看得见的动作，一格一个动作；`action_en` 是同一句的英文（Flux、SDXL 用）。
- `detail: "hands"`：手部特写，提示词改用角色的 hands 锚定。
- `ui_overlay`：数字/评级这种画面信息不要让模型画字，用 `{"type":"rating_plate","text":"丙下"}`，合成时叠上去，提示词里会自动留空。

## 节奏规则（评审会查）
- 第一格必须是远景或全景，先交代在哪。
- 不要连续三格同一景别；情绪高点用特写/大特写，交代用远景。
- 每格 2–8 秒；字幕每行 ≤14 字，每格 1–2 句，字数/秒 ≤6。
- 反转那一格前面给一个「静」的格子（例：先给关键物件一个大特写，下一格才是人倒地）。
- 参考视频的手法：数字和结论（「一百斤」「丙下」）单独一格，放大做成牌子。

样例：`examples/episode/storyboard.json`。

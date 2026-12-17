# 合成

```bash
python3 scripts/compose.py <集目录>/storyboard.json [--panels panels/] [--out output/] [--no-video]
```

产出 `output/`：
- `frames/P01_1.jpg …`：每句字幕一帧（做漫画页、发图文用）。
- `contact_sheet.jpg`：全部格子一页，评审看整体色调和节奏。
- `strip.jpg`：竖版条漫（宽 1080）。
- `video.mp4`：每格按 `duration_s` 播放，按 `camera` 做缓推/缓拉/横移，字幕按句切换。
- `compose_log.json`：每格用的是真图还是占位。

## 版式（与 style-guide 第 7、8 节一致）
- 字幕：底部居中，距底 8%，黑体粗白字 + 深褐 #4E4032 描边 4px，1080p 下 64px。
- 评级牌：深褐底、米白大字、上方刻度尺，画面中央偏上。
- AI 标注：右上角「本视频含AI生成内容」，默认开，别关。

## 进剪映继续做
配音（剪映「文本朗读」选沉稳男声）、音效（秤砣、风声）、BGM（古琴/箫，低音量）。发布时在平台上再勾一次「AI 生成」声明。

占位图只是看节奏用的，评审会把占位格列进重做清单。

# my_skills

我自己写的 Skill 合集。每个 Skill 一个文件夹，放在 `skills/<名字>/` 下，里面有 `SKILL.md`，脚本、参考资料和测试放在同一个文件夹里。

## Skill 列表

| Skill | 做什么 | 版本 |
|-------|--------|------|
| [family-health-translator](skills/family-health-translator/)（爸妈健康翻译官） | 把家人的体检报告、化验单、药盒整理成大白话。**先问年龄，老年人（60 岁及以上，再分 60–64 / 65–79 / 80+）和一般成人分两条线判断**，并按每个人的病史给目标（高血压、2 型糖尿病（含已确诊者的血糖目标）、血脂、痛风、多病共存；另看肾功能、骨密度、血红蛋白和老年用药提醒）。附大字版用药表、复诊问题清单、什么时候必须马上就医。只解读，不诊断，不开药。 | v6 |
| [session-handoff](skills/session-handoff/)（会话交接） | 整理或接手中断的开发任务。记录工作范围、代码版本、验证结果和待查任务，接手时先核对当前状态。 | v1 |
| [astra-video-review](skills/astra-video-review/)（Astra 短视频审片） | 一条命令抽取带时间码的画面，分析音频指标，可选语音转写，让 GPT-6.3 Astra 按前 3 秒钩子、节奏、字幕可读性、信息泄漏、首屏承诺是否兑现五项给出问题清单。 | v1 |

延伸阅读：[GPT-6.3 Astra 短视频审片实测](https://yunova.space/)（文章发布后更新链接）。

## 安装

把对应的 `skills/<名字>/` 文件夹复制到你的 Agent 的 Skill 目录（例如 Claude Code 的 `~/.claude/skills/`），或用支持 GitHub 安装的 Skill 工具：

```bash
npx skills add emptygpt/my_skills --skill family-health-translator
npx skills add emptygpt/my_skills --skill astra-video-review
```

## 说明

- 健康类 Skill 只做信息整理，不替代医生；遇到急症请直接拨打 120 或去急诊。
- 健康类 Skill 的示例和测试数据全部是虚构的；`astra-video-review` 的样例是真实成片的一次审片输出。

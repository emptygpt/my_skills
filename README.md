# my_skills

我自己写的 Skill 合集。每个 Skill 一个文件夹，放在 `skills/<名字>/` 下，里面有 `SKILL.md`，脚本、参考资料和测试放在同一个文件夹里。

## Skill 列表

| Skill | 做什么 | 版本 |
|-------|--------|------|
| [family-health-translator](skills/family-health-translator/)（爸妈健康翻译官） | 把家人的体检报告、化验单、药盒整理成大白话。**先问年龄，老年人（60 岁及以上，再分 60–64 / 65–79 / 80+）和一般成人分两条线判断**，并按每个人的病史给目标（高血压、2 型糖尿病（含已确诊者的血糖目标）、血脂、痛风、多病共存；另看肾功能、骨密度、血红蛋白和老年用药提醒）。附大字版用药表、复诊问题清单、什么时候必须马上就医。只解读，不诊断，不开药。 | v6 |
| [session-handoff](skills/session-handoff/)（会话交接） | 整理或接手中断的开发任务。记录工作范围、代码版本、验证结果和待查任务，接手时先核对当前状态。 | v1 |
| [astra-video-review](skills/astra-video-review/)（Astra 短视频审片） | 一条命令抽取带时间码的画面，分析音频指标，可选语音转写，让 GPT-6.3 Astra 按前 3 秒钩子、节奏、字幕可读性、信息泄漏、首屏承诺是否兑现五项给出问题清单。 | v1 |
| [comic-system](skills/comic-system/)（国风漫画 / 动态漫流水线） | 把小说一章做成漫画或动态漫：改编剧本、角色卡、分镜、生图提示词、批量出图（OpenAI 兼容接口）、漫画分页排版（气泡、旁白、拟声字）、字幕视频合成、评审打分和重做清单。**自带「出错后更新技能」的循环**：出错时记进 `LESSONS.md`，找根因后把规则写回技能，重跑验证再标记已并入。 | v1 |
| [novel-system](skills/novel-system/)（网文写作系统） | 长篇网文一章一章写：立项、细纲和节拍合同、正文、验收（字数、核对、空白读者冷读）、作者修改入账、章节卡。管金手指账本（规则锁定、次数和代价）和「谁在第几章知道什么」。底层可配合开源的 [oh-story](https://github.com/zenstory-ai/oh-story-claudecode)（MIT，单独安装）。 | v1 |
| [novel-to-comic](skills/novel-to-comic/)（小说 → 漫画） | 把上面两个接成一条流程：点子 → 小说 → 漫画。`novel2comic.py` 把书里一章打包成漫画能用的材料（正文、章节卡、人物外貌和状态、读者此时知道什么、金手指规则），出图前查节拍有没有漏、角色卡是否写好、有没有提前剧透，发布前查授权和内容分级。附一本两章的原创样例书。 | v1 |

延伸阅读：[GPT-6.3 Astra 短视频审片实测](https://yunova.space/)（文章发布后更新链接）。

## 安装

把对应的 `skills/<名字>/` 文件夹复制到你的 Agent 的 Skill 目录（例如 Claude Code 的 `~/.claude/skills/`），或用支持 GitHub 安装的 Skill 工具：

```bash
npx skills add emptygpt/my_skills --skill family-health-translator
npx skills add emptygpt/my_skills --skill astra-video-review
npx skills add emptygpt/my_skills --skill comic-system
npx skills add emptygpt/my_skills --skill novel-system
npx skills add emptygpt/my_skills --skill novel-to-comic
```

从小说一路做到漫画，三个都装在同一个 Skill 目录下；想用 oh-story 的立项、写作和去 AI 味，再装它（可选）：

```bash
npx skills add zenstory-ai/oh-story-claudecode -y -g
```

新开一本书：`python3 <novel-system>/scripts/setup.py new <书目录>`。

## 说明

- 健康类 Skill 只做信息整理，不替代医生；遇到急症请直接拨打 120 或去急诊。
- `comic-system` 的样例故事是自编的；出图要自己准备接口，key 只放环境变量 `IMG_API_KEY` / `IMG_BASE_URL`。改编别人的小说前先确认授权，发布时按平台要求标注 AI 生成。
- `novel-system` 和 `novel-to-comic` 是我自己写的部分；oh-story 没有放进本仓库，按它自己的 MIT 许可从原仓库安装。样例书《灯笼铺》是自编的。分级检查只是关键词初筛，发布前还要人看。
- 健康类 Skill 的示例和测试数据全部是虚构的；`astra-video-review` 的样例是真实成片的一次审片输出。

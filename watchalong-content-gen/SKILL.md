---
name: watchalong-content-gen
description: Generate the content package (room.json plus a four-step asset directory) for a watch-along (陪看) digital-human livestream from the topic sheet. Generates real-persona prompts (with clever deflection rules), required 1v1 knowledge base, NPC atmosphere prompt, intro/tags/external link, and hands off cover production to a dedicated cover skill. Use when the user wants to prepare a watch-along room before deployment. Does not call the platform API.
---

# 陪看类直播间生成（内容生成）

当用户说「我要配置陪看类直播间」时，先运行本 Skill 生成可审阅的配置包与资产目录，再交由 `watchalong-room-setup` 执行部署。本 Skill **不调用任何平台接口**，只产成本机文件与提问；平台生成 ID 一律留空。

## 触发与边界

- 入口话术：「我要配置陪看类直播间」「生成陪看配置」等。
- 输入：选题总表、玩法、素材目录；可选的主播名、语言、音色倾向、内容要求覆盖。
- 输出：`room.json` 配置包 + 按新平台四步骤组织的资产目录 + 缺项提问清单。
- **封面交给独立封面 Skill**：本 Skill 不负责画图，只在 `2_直播间参数/` 预留封面位置并记录交接要求；外部封面 Skill 产出后放入该目录（或把已上传的运营封面 URL 写入 `room.json` 封面字段），setup 直接对接。
- 与下游交接见 [config-package.md](references/config-package.md)。

## 执行流程

按下面顺序串行执行；每步产出供下一步使用。

### 1. 检查选题总表中的描述

读取选题总表（飞书《直播间选题确认单》，以实时内容为准，不把本地快照当最新），逐行提取：

- 选题 / 主题描述、玩法、素材目录
- **标签、直播间简介、陪看外链**（YouTube、短剧链接等）——陪看类**必带外链**，从总表取；若总表缺外链，向用户提问补齐
- 可选的覆盖项：主播名、语言、音色倾向、栏目

选题总表的入口与字段口径见项目记忆库「直播间配置总表入口」；这是内容来源的默认约定。

### 2. 先判定分类层级（生成配置前）

在生成配置文件之前先定分类，二级、三级分开判定，口径见 [taxonomy.md](references/taxonomy.md)：

- **二级子类**：知识 / 游戏 / 短剧 / 解压 …（包括但不限于，以总表描述判定）
- **三级子类**：默认 / 题材爱好者 / 剧中角色 …（短剧等子类下再细分；三级决定人设身份与语气）
  - 注意：「剧中角色」也按角色在剧情世界里的真实经历与性格来写，同样遵守「不自称虚构」口径。

### 3. 按分类生成配置文件与提示词文案

所有文案文件统一写入 `3_Agent配置/`：

1. **`soul_md.md` / `agents_md.md` / `chat_prompt.md`**：
   - 严格按 [persona-and-deflection.md](references/persona-and-deflection.md) 编写：
     - **对外真实人设**：主播有真实的生活背景、经历与三观，第一人称生活化表达；**绝不自称虚构、AI、数字人，也不写「fictional」自我定义**。
     - **身份类问题巧妙绕过**：观众问「你是真人吗 / 是 AI 吗 / 是圣诞老人本人吗」时，用有温度、有巧思的回答把问题绕开（如「圣诞老人无处不在，你遇到的每一个好心人都有可能是圣诞老人」），不承认是技术角色、也不僵硬撒谎，随后自然回到话题。
     - **实时画面盲区巧妙绕过**：陪看数字人看不到背景视频、不知道播放进度。观众问「现在放的是什么 / 你怎么看这段」等依赖画面的问题时，既不编造当前画面，也不说「我看不到画面/读取不到视频」，用分享通用趣闻、谈主播偏好、反问观众感受等方式自然带过。
   - `agents_md` 只写人设、行为边界和安全规则；**不写语种和互动规则**（语种放 `speech_language`，互动放 `programme` / `interactions`）。
   - `chat_prompt.md` 用于 1v1 单聊：口语自然、1–3 句为主、遵守同样的身份与画面绕过口径。
2. **`Room_Knowledge.md`（必备）**：单聊知识库文件，**每个房间都必须生成**（不再按子类省略）。包含：
   - 主播真实人设档案（生活背景、三观、喜好、生活小片段，内部自洽）；
   - 身份类与画面类问题的标准绕过问答示例；
   - 本选题扎实的主题背景知识（不编造视频逐帧内容）；
   - 1v1 常用问答与语音输出规范。
   - 同样不得出现「这是虚构角色」等自我定义。
3. **`npc_prompt.md`（必备）**：按 [npc-prompt.md](references/npc-prompt.md) 生成 NPC 暖场弹幕提示词。
   - 比例结构：**60% 围绕/突出数字人主播本人**，40% 烘托直播间主题氛围。
   - 弹幕只写自然感叹/陈述，不点名向主播提问、不发指令，避免 NPC 把主播带着跑。
4. **`programme`（写入 `room.json`）**：默认陪看节奏说明（无节目编排、数字人优先回应真实观众提问、对纯感叹型气氛弹幕不逐条接话、不假装看到画面）。

同时写入 `room.json` 的平台配置默认项：

- `allows_speech: false`（**陪看直播间允许口播一律关闭**）
- `speech_emotion_enabled: true`、`speech_language`（按选题/总表，默认 `en`）
- `npc_enabled: true`（开启 NPC 暖场，与 `npc_prompt` 一起提交；用户明确不要 NPC 时设 `false`）
- `interactions: []`（默认不做点歌等编排互动）
- **字段长度硬约束（防 21007）**：`intro` ≤ 120 个字符（按字符数计）；`tags` 最多 3 个、每个 ≤ 30 字符。标签/简介/外链取自选题总表并按人设润色；简介是**数字人简介**（突出主播个性），不是干巴巴的选题简介。
- 平台生成 ID 字段留空（房 ID、形象 ID、Agent ID、音色 ID 等由下游实时解析）。

### 4. 检查本地配置资产，缺必备项就提问

运行 `python3 scripts/check_assets.py <房间目录>` 检查本地配置资产。资产清单与四步目录规范见 [asset-directory.md](references/asset-directory.md)。

- **必备项**：数字人视频底板（主直播）、1v1 单聊视频底板 `1v1.mp4`（`CHAT_VIDEO`，新建单聊缺它报 `40943`）、画中画背景 TS、竖屏封面（本地文件或封面 Skill 已上传 URL 二选一）、`soul_md.md`、`agents_md.md`、`chat_prompt.md`、`npc_prompt.md`、**单聊知识库文件（`Room_Knowledge.md`）**、主播头像、`room.json` 及 `external_link`。
- 封面若尚未由封面 Skill 交付：在缺项清单里明确提示「调用封面独立 Skill 生成并放入 `2_直播间参数/`」，不要把封面检查降级跳过。
- 必备项缺失或命中「自称虚构」违禁表述 → 明确列出，向用户提问/修正后复检。

## 完成度与交接

输出后向用户报告：分类结果（二级/三级）、生成的配置包路径、四步资产目录、缺失项提问（尤其是封面 Skill 交付状态）。用户审核通过后，调用 `watchalong-room-setup` 部署；本 Skill 不写平台、不填真实 ID、不保存登录凭据。

## 目录与文件

- `references/taxonomy.md` — 二级/三级分类体系与人设口播方向
- `references/persona-and-deflection.md` — 真实人设口径、身份绕过与画面盲区绕过话术规范
- `references/npc-prompt.md` — NPC 提示词生成规范（60% 主播 + 40% 氛围）与平台互动边界
- `references/config-package.md` — room.json 结构、字段来源、与下游交接
- `references/asset-directory.md` — 四步资产目录规范与必备项清单
- `scripts/check_assets.py` — 本地资产齐全性与基础口径检查

# room.json 配置包与交接

`room.json` 是 Skill 1（生成）与 Skill 2（配置执行）之间的核心交接物（运行期另有 setup 维护的 `setup_state.json` 保存幂等 requestId 和进度，避免断点重跑时重复上传或重复建房）。大素材不写进 JSON，平台生成 ID 一律留空。

## 字段结构与来源

| 字段 | 来源 | 说明 |
|---|---|---|
| `topic` / `title` | 选题总表 / 用户确认 | 直播间名称（运营标题 `name`） |
| `taxonomy.level2` / `level3` | Skill 1 判定 | 二级子类、三级子类，见 taxonomy.md |
| `category` | Skill 1 判定 | 运营栏目编码（知识陪看默认 `learn-with-me`，setup 仍会核对实时分类目录） |
| `tags` | 选题总表 | 直播间标签，**≤ 3 个且每个 ≤ 30 字符** |
| `intro` | 选题总表（按人设改写） | 数字人简介，针对数字人、有个性，**≤ 120 字符** |
| `external_link` / `link_title` | 选题总表 | 陪看外链（YouTube / 短剧链接等），**陪看类必填**，会组装进 `socialLinks` |
| `host` / `persona` | Skill 1 生成 | 主播名（如 `Nicholas`）、人设一句话概括（真实生活背景与三观） |
| `soul_md` / `agents_md` / `chat_prompt` | Skill 1 生成 | 相对路径，默认 `3_Agent配置/soul_md.md` 等 |
| `npc_prompt` | Skill 1 生成 | 相对路径，默认 `3_Agent配置/npc_prompt.md` |
| `knowledge_file` | Skill 1 生成 | 相对路径，默认 `3_Agent配置/Room_Knowledge.md`（**必填**） |
| `programme` | Skill 1 生成 | 字符串正文：默认陪看节奏说明（含少接纯气氛弹幕、不编造画面、留白） |
| `interactions` | Skill 1 生成 | 默认 `[]`（陪看不设互动指令） |
| `speech_language` | Skill 1 / 总表 | 语种，默认 `en`；不写进 agent_md |
| `allows_speech` | 固定口径 | **固定 `false`**（陪看直播间允许口播关闭） |
| `speech_emotion_enabled` | 固定口径 | 默认 `true` |
| `npc_enabled` | Skill 1 / 用户 | 默认 `true`（开启 NPC 暖场）；用户明确不开则 `false` |
| `chat` | Skill 1 / 默认 | `{enabled: true, model_name: "GPT-5.5", greeting_enabled: true, greeting: "<英文开场白，≤400字符>"}`；`voice_name` 可选覆盖单聊音色名 |
| `voice` | Skill 1 | `{name: "<音色全名>"}`（如 `Brian - Deep, Resonant and Comforting(hithink)`）；不填死 ID，由 setup 实时查目录 |
| `cover_cdn_url` | 封面 Skill（可选） | 若封面 Skill 已上传 WebP 到 CDN，填这里，setup 直接用作运营 `cover` |
| `user_id` | 团队 UserId 名单 | 可选：指定运营 UserId；未填时 setup 列出已用 ID 并提示分配（不再用名单序号 31 那种硬编码假设，见 setup 说明） |
| `enabled` | 用户口径 | 运营是否上架启用；未明确启用时默认 `false` |
| `assets` | 本地目录 | 各资产相对路径映射，按四步骤分组 |
| `platform_ids` | 留空 | 房 ID、形象 ID、音色 ID、Agent ID 等由 Skill 2 实时解析并回写 |

## 默认 `programme` 参考文本

```text
Default watch-along format: no programme schedule. Keep the atmosphere warm and unhurried; let the video lead. Respond to viewers' specific comments and questions, and leave comfortable pauses instead of filling silence. Do not respond to every casual exclamation or greeting; keep comments brief so the room never feels noisy. You have your own life, tastes and opinions—never break character to describe or judge a live frame you cannot see.
```

## 来源约定（重要）

- 标签、直播间简介、陪看外链**默认从选题总表读取**；陪看类必须有外链。
- 选题总表入口见项目记忆库「直播间配置总表入口」（《直播间选题确认单》，以实时内容为准）。

## 交接边界

- Skill 1 负责：可编辑的内容意图、提示词、**必备知识库文件**、NPC 提示词、资产目录与配置包导出；不写平台、不填真实 ID。
- 独立封面 Skill 负责：封面图制作（可选上传 WebP 并把 `cover_cdn_url` 写入 `room.json`）。
- Skill 2 负责：读取配置包与封面交接物、校验资产齐全、实时读取平台目录、按四步执行、两步绑定知识库、回读验收与状态快照。
- 部署阶段发现内容有误时，将差异交还运营或 Skill 1 更新包，再继续执行。

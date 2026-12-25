# 陪看类直播间 Skill（生成 + 配置）

两个可独立调用的 Skill（当前均为 **v0.2.0**），通过 `room.json` 配置包与按新平台四步骤组织的资产目录交接，封面由外部独立封面 Skill 协同交付：

| Skill | 职责 | 是否调用平台 |
|---|---|---|
| `watchalong-content-gen` | 从选题总表取数、定二级/三级分类、生成配置包与四步资产目录、检查资产并提问缺项 | 否 |
| `watchalong-room-setup` | 校验资产与分类、提问正式/测试环境、按四步执行部署、遇错先报流程继续、回读验收 | 是 |

## 运行逻辑

```mermaid
flowchart TD
    U["用户：我要配置陪看类直播间"] --> G1

    subgraph SKILL1["Skill 1 · watchalong-content-gen v0.2.0（内容生成，不调平台）"]
        direction TB
        G1["1. 读选题总表：主题 / 玩法 / 素材目录<br/>取标签、简介、陪看外链（陪看必带外链）"] --> G2["2. 先定分类层级：二级子类 + 三级子类"]
        G2 --> G3["3. 生成文案与配置包<br/>真实人设口径：有生活背景与三观，绝不自称虚构/AI<br/>两类绕过：身份追问巧妙绕过 + 实时画面盲区不编造不露怯<br/>soul_md / agents_md / chat_prompt<br/>必备 Room_Knowledge.md（单聊知识库）<br/>npc_prompt.md（60% 主播 + 40% 主题氛围，不发问句/指令）<br/>room.json：allows_speech=false、npc_enabled=true、interactions=[]<br/>programme（少接纯感叹弹幕）+ intro≤120 + tags≤3"]
        G3 --> G4["4. 本地预检 check_assets.py<br/>检查底板/1v1.mp4/TS/封面/头像/四个提示词/知识库/外链<br/>扫描自称虚构违禁表述"]
        G4 --> G5{"必备项齐全？"}
        G5 -->|"缺失"| G6["列出缺项并提问补齐"] --> G4
    end

    subgraph COVER["封面独立 Skill（外部协作）"]
        CV1["制作直播间封面"] --> CV2["交付方式二选一：<br/>① 封面文件写入 2_直播间参数/（推荐 WebP + JPG）<br/>② 已上传 WebP 写入 room.json 的 cover_cdn_url"]
    end

    G5 -->|"齐全"| HAND["按新平台四步骤组织资产目录<br/>① 1_数字人信息（底板 + 1v1.mp4）<br/>② 2_直播间参数（封面 + 背景 TS）<br/>③ 3_Agent配置（4 个提示词 + Room_Knowledge.md）<br/>④ 4_运营配置与建房（主播头像）"]
    CV2 --> HAND

    HAND -->|"交接：room.json + 四步目录 + 封面"| C1

    subgraph SKILL2["Skill 2 · watchalong-room-setup v0.2.0（部署执行，Ego Lite）"]
        direction TB
        C1["1. 离线预检 room_setup.py check<br/>确认环境：--env prod 或 --env test（必填）"] --> C2["一键执行 apply：Python 计划 + ego_runner.js<br/>setup_state.json 持久化进度与 sha256 上传缓存<br/>确定性 requestId，中断直接重跑续传"]
        C2 --> C3["① 数字人信息<br/>优先 draft/create + avatar/select 复用已发布形象<br/>否则 avatar/create + task/detail 轮询<br/>avatar/step/save 发布：initialTemplateName + allowsSpeech=false"]
        C3 --> C4["② 直播间参数<br/>封面 WebP 自动转 JPG 传 ROOM_COVER；背景传 TS<br/>chat/update：新建带 CHAT_VIDEO 防 40943，MODEL 音色防 40934，behavior 带提示词<br/>知识库两步：upload 得 fileId → confirm（合并已有 fileIds + 带 pendingId，50209 重试不重传）→ 回读"]
        C4 --> C5["③ Agent 配置<br/>agent/create 或 update（UT 走查询参数）<br/>allows_speech=false、initial_template_name<br/>npc_config 写入 npc_prompt.md"]
        C5 --> C6["④ 运营配置与建房<br/>public-assets 传头像与封面 → create 或 update（对齐 hie 字段）<br/>显式传直播 avatarId；publish/unpublish 对齐 enabled<br/>遇 40931/SYNCING 自动换新干净草稿恢复（最多一次）"]
        C3 -.->|"遇错记录 problems 流程继续"| ERR["问题清单汇总<br/>知识库必备项失败单独明确上报"]
        C4 -.-> ERR
        C5 -.-> ERR
        C6 -.-> ERR
        C6 --> C7["回读验收：config/detail、agent/detail、detail、knowledge/detail<br/>回写 room.json 与当前后台状态.json / 部署结果汇总.json"]
    end

    style SKILL1 fill:#eef7ff,stroke:#4a90d9
    style COVER fill:#f3efff,stroke:#8b6ce0
    style SKILL2 fill:#fff8ec,stroke:#e0a040
```

同图也单独保存为 [陪看类直播间_Skill运行逻辑.mmd](陪看类直播间_Skill运行逻辑.mmd)，便于下载编辑。

## 共同口径（v0.2.0）

- 新配置房间**按新平台四步骤组织资产**（数字人信息 / 直播间参数 / Agent 配置 / 运营配置与建房），不再分旧四平台目录。
- **人设对外真实**：主播有生活背景和三观，绝不自称虚构/AI；身份追问与实时画面盲区（看不到背景视频和进度）都用巧妙话术绕过，不编造当前画面也不暴露技术盲区。
- **单聊知识库必备**：gen 每个房间必生成 `Room_Knowledge.md`；setup 必走「`chat/knowledge/upload` 上传 → `chat/knowledge/confirm` 保存（合并已有 fileIds、携带 pendingId 重试 50209）」两步并回读。
- **封面交给独立封面 Skill**：gen/setup 不内置封面绘图；封面 Skill 交付本地封面（WebP 自动转 JPG 供 `ROOM_COVER`）或 `cover_cdn_url`。
- **陪看「允许口播」关闭**：`allowsSpeech` / `allows_speech` 默认 `false`；默认底板字段用新版 `initialTemplateName` / `initial_template_name`。
- **NPC 提示词**：gen 生成 `npc_prompt.md`（60% 主播 + 40% 主题氛围，只发感叹夸赞不发问句指令）；setup 提交 `npc_config`（默认开启）。平台暂无「数字人不回复 NPC」硬开关，采用提示词 + `programme` + `interactions: []` 软约束。
- **标签、直播间简介、陪看外链**从选题总表读取；陪看类必带外链；`intro` ≤120 字符、`tags` ≤3 个且每个 ≤30 字符。
- 分类在生成配置前判定：二级（知识/游戏/短剧/解压…）+ 三级（默认/题材爱好者/剧中角色…）。
- 检索/记忆新后台内置默认开启；`audienceAvailable` 是只读运行状态、非配置项。
- 真实账号、Cookie、Token、真实房间 ID 不进入本仓库。

## 与旧 Skill 的关系

- `watchalong-live-config`：旧四平台流程（FaceMarket / FastDH / Manager / VivaLive 分开配置），历史环境过渡用。
- `watchalong-live-config-refactor`：重构平台单房间配置实测版；本仓库的 `watchalong-room-setup` 复用了它的四步流程、接口清单与 Ego 操作参考。

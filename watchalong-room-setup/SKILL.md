---
name: watchalong-room-setup
description: Deploy a prepared watch-along (陪看) room configuration package to the refactored VivaLive unified admin (vivalive-management, room-configuration). Use after watchalong-content-gen and the standalone cover skill produce room.json and the four-step asset directory; enforces mandatory 1v1 knowledge base (upload -> confirm two-step), watch-along allows_speech=false, cover skill handoff, NPC prompt, and idempotent resumable execution via Ego Lite.
---

# 陪看类直播间配置（部署执行 · v0.2.0）

运行本 Skill 前，`watchalong-content-gen` 应已产出 `room.json` 与按四步骤组织的资产目录，**封面独立 Skill** 应已交付封面（本地文件或 `cover_cdn_url`）。本 Skill 只负责部署与回读，不重新生成人设、简介、标签或外链。

## 0.2.0 硬性口径（务必遵守）

1. **单聊知识库是必备项，绝不标非必填**：`room.json` 的 `knowledge_file`（默认 `3_Agent配置/Room_Knowledge.md`）必须存在。平台绑定必须跑通**两步**：
   - 第一步 `POST /live-room/v1/chat/knowledge/upload?roomId=...&fileName=...&chatAvatarId=...`（Body 为文件原始字节，`application/octet-stream`），拿到 `fileId`；
   - 第二步 `POST /live-room/v1/chat/knowledge/confirm`，Body `{roomId, chatAvatarId, fileIds, pendingId?}`，把**本次上传的 `fileIds` 与 `detail` 里已绑定的 `fileIds` 合并**后提交（若 `detail.pendingId` 非空必须带回）。
   - 最后回读 `chat/knowledge/detail` 确认绑定可见；遇到 `50209 Knowledge service unavailable` 复用已上传 `fileId` 重试 confirm（最多 5 次），**绝不重新上传文件**。详见 [four-step-flow.md](references/four-step-flow.md)。
2. **封面交给独立封面 Skill 对接**：gen 与本 Skill 都不画图。封面交接方式二选一：
   - 本地文件：`2_直播间参数/` 下的封面图（推荐 500×700 WebP + JPG，或 PNG/JPG）。注意 `material/upload` 的 `ROOM_COVER` **只收 JPG/PNG**（WebP 报 `21007`），脚本会自动用 `sips`/`ffmpeg` 把 WebP 转一份 JPG 用于内部 `roomConfig.covers`；运营卡片 `cover` 上传 `public-assets/v1/upload` 可直接用 WebP。
   - CDN URL：`room.json` 的 `cover_cdn_url`（或 `assets["2_直播间参数"]["竖屏封面"].cdnUrl`）直接用作运营卡片 `cover`。
3. **陪看直播间「允许口播」固定关闭（`allows_speech: false`）**：
   - 第 1 步 `avatar/step/save`：`selection.templates[].allowsSpeech = false`（驼峰），且默认底板字段用 **`selection.initialTemplateName`**（值为默认底板 `resourceId`，不再用 `initialTemplateCategory`）。
   - 第 3 步 Agent Body：`templates[].allows_speech = false`（下划线），初始模板字段为 `initial_template_name`。
   - 除非用户在任务中明确要求开启并设 `room.json` `force_allows_speech: true`，一律写 `false`。
4. **NPC 提示词**：`npc_enabled` 默认 `true`，`npc_config: {enabled: true, prompt: <npc_prompt.md 正文>}`。平台目前**没有**「NPC 只烘托、数字人绝不回复 NPC」的硬隔离开关；靠 gen 生成的 NPC 提示词（不提问不发指令）+ `programme`（少接纯感叹弹幕）+ `interactions: []` 做软约束。
5. **单聊参数**：
   - 新建单聊（当前无 `chatAvatarId`）必须传 `chatVideoAssetId`（`kind=CHAT_VIDEO`，来自 `1_数字人信息/1v1.mp4`），否则报 `40943`；已有 `chatAvatarId` 时不传 `chatVideoAssetId`。
   - `chat/update` 支持 `behavior: {prompt: <chat_prompt.md>, enableGreeting, greeting(≤400字符)}`。
   - 单聊音色必须来自 `voice/list {source:"MODEL", modelId: 单聊模型ID}`（如 GPT-5.5），不能把主直播 hithink 的 `voiceId` 直接塞给单聊（会报 `40934`）。脚本按主音色名称前缀自动匹配同名 MODEL 音色。

## 执行方式（优先一键脚本，禁止每步手写重复 heredoc）

统一入口是 `scripts/room_setup.py`，一条命令完成「预检 → 生成 `setup_plan.json` → 在 Ego Lite 里跑 `ego_runner.js` → 回读验收与状态快照」：

```bash
# 1) 纯离线预检（不写平台，不联网）
python3 <skill_dir>/scripts/room_setup.py check <房间目录> [--room-id <已有运营房ID>]

# 2) 查看将执行的配置计划（生成 setup_plan.json，不联网）
python3 <skill_dir>/scripts/room_setup.py plan <房间目录> [--room-id <已有运营房ID>]

# 3) 正式部署（--env 必填，避免误写环境）
python3 <skill_dir>/scripts/room_setup.py apply <房间目录> --env prod \
  [--room-id <已有运营房ID>] [--user-id <16位hex>] [--enabled true|false] [--keep-space]
```

- 沙箱限制：若普通沙箱无法连接 Ego，使用已验证的提升权限方式执行 `apply`。
- 运行环境：需要本机已安装并登录 `ego-browser`（Ego Lite）；脚本通过 `ego-browser nodejs`（stdin 传脚本）执行，内部用 `p.setInputFiles` + 页面内后台 Promise（`window.__wlJobs`）上传大文件，短 `evaluate` 轮询结果，不会触发 `evaluate` 15 秒超时。
- 环境对应：正式 `https://www.vivalive.ai`、测试 `https://www-test.vivalive.ai`，接口前缀均为 `/viva-live-business-admin`。**用户未明确指定正式/测试时先问，再跑 `apply`。**

## 效率与稳定性机制（内置在脚本里）

- **断点与幂等**：所有进度、上传后的 `assetId`/`fileId`（按文件内容 sha256 缓存）、`avatarId`、`draftRoomId`、`opsRoomId`、`userId`、问题清单持久化在 `<房间目录>/setup_state.json`。中断后直接重跑同一条 `apply` 命令续跑，不会重复传 200MB 的 TS 或重复建形象。
- **确定性 requestId**：`avatar/create`、`chat/update`、`room-config`、`live-room/v1/create` 的 `requestId` 按目标草稿/房间 UUID 确定性生成（`live-room/v1/update` 按前端约定不传 `requestId`）。
- **草稿卡死快速绕开（`SYNCING` / `40931`）**：若建房报 `40931 Upstream result must be reconciled` / `50201` 或草稿 `configStatus == SYNCING`，**不要反复换 requestId 重试**（平台无公开手动对账接口）。脚本会最多一次自动通过 `draft/create` + `avatar/select` 复用已发布 `avatarId` 开干净草稿（秒级，省去约 3 分钟重建形象），在新草稿重跑第 2、3 步后再建房。
- **错误处理**：各步遇错记录到 `state.problems` 并打印 `[setup][PROBLEM]`，尽量继续后续步骤；最终汇总到 `4_运营配置与建房/部署结果汇总.json`。**例外**：知识库两步绑定失败属于核心必备项失败，会在摘要与 `problems` 中明确标红，交付时必须向用户说明，不可谎称已完成。
- **`roomConfig.name` 与运营 `name` 不一致的 40908**：若房间已建上游房，`manager-room/update` 偶发报 `40908`，脚本记录问题并继续（运营对外标题以 `live-room/v1/update` 的 `name` 为准，不受影响）。

## 人工介入 / 排障参考

- 需要手动排障或在页面上核对时，再阅读：
  - [four-step-flow.md](references/four-step-flow.md) — 四步请求体、知识库两步、字段名对照
  - [api-reference.md](references/api-reference.md) — 完整接口清单与错误码表
  - [ego-operations.md](references/ego-operations.md) — Ego Lite 文件上传、长任务、任务空间管理坑点
- 单独检查媒体规格：`python3 scripts/check_media.py <背景.ts> <封面图>`（`NOTE:` 前缀为提示不阻断，`exit 0`）。

## 交付验收（必须回读）

部署后核对脚本打印的 `SETUP_SUMMARY_JSON` 与 `<房间目录>/4_运营配置与建房/当前后台状态.json`：

- 运营 `detail`：`name`（英文/目标标题）、`enabled`、`cover`、`tags`、`intro`、`socialLinks`、`userId`；
- `config/detail`：`chatEnabled`、`chatStatus == "COMPLETED"`、`chatAvatarId`、`avatarId`、`vivaliveRoomId`；
- `chat/knowledge/detail`：`files` 非空（包含本次 `Room_Knowledge.md`）；
- `agent/detail`：`templates[].allowsSpeech` 全为 `false`（默认陪看口径）、`npcConfig.enabled` 与 `npcPrompt` 符合预期、`npc_config`/`npcConfig.prompt` 非空（开启时）；
- 三阶段分开表述：数字人发布、运营上架（`enabled=true`）、实际开播（`liveState == "LIVE"`）互不等价，`CREATED` 不得说成「已开播」。

真实账号、Cookie、Token、真实房间 ID 不写入本 Skill 仓库；凭据只留在会话或 Ego 浏览器登录态中。

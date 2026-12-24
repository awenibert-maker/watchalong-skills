---
name: watchalong-room-setup
description: Deploy a prepared watch-along (陪看) room configuration package to the refactored VivaLive unified admin (vivalive-management, room-configuration). Use after watchalong-content-gen produces room.json and the four-step asset directory; asks for target environment, executes the four steps, reports problems without stopping, and verifies by read-back.
---

# 陪看类直播间配置（部署执行）

运行本 Skill 前，`watchalong-content-gen` 应已产出 `room.json` 与按四步骤组织的资产目录。本 Skill 只负责部署与回读，不重新生成人设、简介、标签或外链；若发现配置包内容有误，把差异交还运营或 Skill 1 更新后再继续。

## 执行流程

### 1. 检查本地配置资产与分类，提问环境

- 检查每个本地配置资产是否齐全（可用 `scripts/check_assets.py <房间目录>`），并读取 `room.json` 中 `taxonomy`（二级/三级子类）与 `assets` 路径映射。
- **弹出提问：正式环境还是测试环境？**
  - 正式环境：`https://www.vivalive.ai/vivalive-management/#/room-configuration`
  - 测试环境：`https://www-test.vivalive.ai/vivalive-management/#/room-configuration`
- 确认环境与登录态（见 [ego-operations.md](references/ego-operations.md)），实时读取分类 / TTS / 模型 / 音色目录，不硬编码 ID。

### 2. 开始配置（遇错先报，流程继续）

按新平台四步骤顺序执行，每一步先回读再进入下一步，详细字段与请求体见 [four-step-flow.md](references/four-step-flow.md)，接口清单见 [api-reference.md](references/api-reference.md)：

1. **数字人信息**（对应 `1_数字人信息/`）：上传底板与头像 → 新建或复用形象 → 发布。
2. **直播间参数**（对应 `2_直播间参数/`）：上传封面与画中画背景 TS → 开通单聊 → 提交 `roomConfig`。
3. **Agent 配置**（对应 `3_Agent配置/`）：提交 `agent_md`、`soul_md`、知识库、`programme`、`interactions`、`speech_language`、`speech_emotion_enabled`、`npc_config`。
4. **运营配置与建房**（对应 `4_运营配置与建房/` + `room.json`）：上传主播头像 → 建房，填分类、标签、简介、陪看外链（`socialLinks`）、排序、启用状态等。

**错误处理口径**：配置时遇到问题（某步失败、字段冲突、素材规格不符、目录缺项等）**先明确报出来，但流程继续走**，把所有问题汇总到「问题清单」，不因单步失败中断其余步骤或其余房间；最后在结果清单里逐条列出问题与影响范围。

### 3. 回读验收与状态快照

用 `config/detail`、`agent/detail`、`detail`、`avatar/resources` 四个读取接口回读验收；把回读结果、各 ID、执行状态与问题清单保存为状态快照。

## 关键口径（务必遵守）

- **房间身份**：`roomId` 是统一后台本地房 ID；`vivaliveRoomId` 是上游房 ID；`avatarId` 等于直播形象；`chatAvatarId` 是后台自动创建的单聊形象；以详情回读为准。
- **模板名**：`templates[].name` 与 `initial_template_category` 使用资源 `resourceId`。
- **版本**：每个写请求带当前 `expectedUpdateTime`，下一步用新回读的 `updateTime`，冲突时重新读取而非重试。
- **三阶段分开**：数字人发布、运营启用、实际开播互不等价，不得写成「已开播」。
- **Agent 分工**：`agent_md` 只写人设、行为边界和安全规则，不写语种与互动规则；语种用 `speech_language`，互动写在 `interactions`；`speech_emotion_enabled` 默认开启。
- **角色标签**：`roles`（Pet/Cartoon）仅适用于非真人形象，真人主播留空。
- **检索/记忆**：新后台内置默认开启，不需按子类另行配置。
- **`audienceAvailable`**：只读运行状态字段、与 `liveState=LIVE` 对应，非配置项，忽略。
- **分类与外链**：分类、标签、简介、陪看外链取自 `room.json`（源自选题总表）；陪看类必须有外链，缺失时先报出问题但流程继续，并提示补齐。
- **知识库**：走「上传 → 保存知识库」两步，服务端 `50209 Knowledge service unavailable` 属临时不可用，可复用已上传 `fileId` 重试。

## 目录与文件

- `references/four-step-flow.md`、`api-reference.md`、`ego-operations.md` — 复用自重构版配置 Skill 的实测接口与操作要点。
- `scripts/check_media.py` — 背景 TS / 封面规格检查。
- `scripts/credentials.py` — 本机凭据模板（不进仓库）。
- 真实账号、Cookie、Token、房间 ID 不写入可分发 Skill；凭据只留在会话或本机用户目录。

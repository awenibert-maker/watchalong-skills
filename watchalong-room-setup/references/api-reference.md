# 接口清单（重构测试环境）

**统一基址**：`https://www.vivalive.ai/viva-live-business-admin`
**前端脚本**：`/vivalive-management/assets/index-DshMrMjq.js`（本次核对版本）
**统一约定**：所有请求 `POST`；JSON 用 `application/json`；文件用 multipart 或原始 Blob；同源 `credentials: include`；业务成功 `code == "10000"`，数据在 `data`。

证据标记：✓ 已实测读写成功；△ 前端存在真实调用、结构来自前端代码，写入行为待单独实测。

## 1. 认证与目录

| 路径 | 入参 | 用途 | 证据 |
| --- | --- | --- | --- |
| `/admin-auth/v1/me` | — | 当前登录状态 | ✓ |
| `/admin-auth/v1/login` | `username`、`password` | 登录（交互） | △ |
| `/live-category/v1/list` | — | 分类目录 `category/name/sortNum` | ✓ |
| `/live-room/v1/tts/list` | — | TTS 引擎 `ttsUid/name/provider` | ✓ |
| `/live-room/v1/model/list` | `{}` | 单聊模型 `modelId/name` | ✓ |
| `/live-room/v1/voice/list` | `{source:"TTS",ttsUid}` 或 `{source:"MODEL",modelId}` | 音色 `voiceId/name/sampleUrl` | ✓ |
| `/live-room/v1/avatar/labels` | `{types:["role"]}` | 角色标签（Pet/Cartoon） | ✓ |
| `/live-room/v1/avatar/list` | `{pageNo,pageSize}` | 已有形象，`items[].mode == "Advanced"` 可选 | ✓ |
| `/live-room/v1/avatar/detail` | `{avatarId}` | 形象资料、音色、视频、aliases | ✓ |

## 2. 读取（回读验收）

| 路径 | 入参 | 关键返回 |
| --- | --- | --- |
| `/live-room/v1/list` | `pageNo/pageSize` + 筛选 | `data.items` 房间列表 |
| `/live-room/v1/detail` | `{roomId}` | 运营房字段、`liveState`、`vivaliveRoomId`、`avatarId` |
| `/live-room/v1/config/detail` | `{roomId}` | `configStatus`、`updateTime`、`roomConfig`、`materials`、`chat*`、`agentId` |
| `/live-room/v1/agent/detail` | `{roomId}` | `agentScenarioId`、`scenario.config`（camelCase） |
| `/live-room/v1/avatar/resources` | `{roomId}` | `videos[].resourceId`、`isDefault`、`ttsUid`、`voiceId`、`templatePublished` |

## 3. 数字人与素材写入

| 路径 | 入参 | 说明 | 证据 |
| --- | --- | --- | --- |
| `/live-room/v1/material/upload` | 图片：multipart `file/kind/roomId?/orientation?`；视频：原始 Blob + 查询 `kind/roomId?/extension` | `kind`：`AVATAR_VIDEO`、`AVATAR_COVER`、`ROOM_COVER`、`BACKGROUND_VIDEO`、`SINGING_VIDEO`；背景 TS 用 `video/mp2t`，唱歌 MP4 用 `video/mp4` | ✓ |
| `/public-assets/v1/upload` | multipart `file` | 运营展示图、主播头像 | ✓ |
| `/live-room/v1/avatar/create` | `{requestId,purpose:"LIVE",live:{avatarName,profile?,coverAssetId?,abilities:{ttsUid,advanceVoiceUid},videos:[{assetId,name,isDefault}]}}` | 新建直播形象与本地草稿，返回异步状态 | ✓ |
| `/live-room/v1/task/detail` | `{roomId,requestId}` | 轮询 `SUBMITTING/PROCESSING` → `COMPLETED`；失败 `FAILED/TIMEOUT` | ✓ |
| `/live-room/v1/draft/create` | `{requestId}` | 先建本地草稿再引用已有形象 | △ |
| `/live-room/v1/avatar/select` | `{roomId,expectedUpdateTime,avatarId}` | 绑定已有形象 | △ |
| `/live-room/v1/avatar/update` | `roomId/expectedUpdateTime` + 资料或 `abilities` | 修改形象资料/音色 | △ |
| `/live-room/v1/avatar/video/upload` | 原始二进制 + 查询 `roomId/expectedUpdateTime/extension` | 追加底板，返回转码任务 | △ |
| `/live-room/v1/avatar/video/task` | `{roomId,taskId}` | 轮询 `PENDING/PROCESSING/RETRY_WAIT` → `SUCCESS`（需有 `resourceId`） | △ |
| `/live-room/v1/avatar/video/update` | `{roomId,expectedUpdateTime,action,resourceId}` | `DEFAULT` 设默认 / `DELETE` 删草稿视频 | △ |
| `/live-room/v1/avatar/video/alias/query` | `{roomId,aliasName}` | 解析发布绑定 | △ |
| `/live-room/v1/avatar/step/save` | `{roomId,expectedUpdateTime,avatarId,publish,profile?,selection:{initialTemplateCategory,templates:[{name,document,allowsSpeech}]}}` | 保存模板并按 `publish` 发布数字人 | ✓ |

## 4. 房间设置、Agent、运营建房

| 路径 | 入参 | 说明 | 证据 |
| --- | --- | --- | --- |
| `/live-room/v1/chat/update` | `{roomId,expectedUpdateTime,enabled,requestId,modelId?,voiceId?}` | 创建/更新单聊 | ✓ |
| `/live-room/v1/room-config/save` | `{roomId,expectedUpdateTime,requestId,roomConfig}` | 无上游房时保存房间配置 | ✓ |
| `/live-room/v1/manager-room/update` | 同上 | 已有 `vivaliveRoomId` 时更新 | △ |
| `/live-room/v1/agent/create` | 查询 `roomId/expectedUpdateTime`，Body 为 Agent 配置对象 | 新建 Agent/scenario | ✓ |
| `/live-room/v1/agent/update` | 同上 | 已有 scenario 时更新 | ✓ |
| `/live-room/v1/create` | `{draftRoomId,expectedUpdateTime,requestId,...运营字段}` | 从草稿建房，自动建立上游房 | ✓ |
| `/live-room/v1/update` | `{roomId,expectedUpdateTime,vivaliveRoomId,...运营字段}` | 更新已有房 | △ |
| `/live-room/v1/publish` / `/live-room/v1/unpublish` | `{roomId}` | 运营启用/停用（非直播开播） | ✓ |

### 运营字段（`create` / `update`）

`userId`、`name`、`cover`、`userName`、`userAvatarUrl`、`broadcastMode`、`category`、`featured`、`sortNum`、`enabled`、`vivaliveRoomId`、`avatarId`、`intro`、`introLinks`、`quickComments`、`songRequest{enabled,queueTheme}`、`tags`、`socialLinks`。

### Agent Body 字段（`Jb()`）

`agent_md`、`soul_md`、`programme`、`interactions[{id,instructions}]`、`templates[{name,document,allows_speech}]`、`speech_language`、`speech_emotion_enabled`、`initial_template_category`、`npc_config{enabled,prompt}`。

## 5. 直播控制与排期（配置后使用，不属本 Skill 写入范围）

| 路径 | 入参 |
| --- | --- |
| `/live-room/v1/manager-session/start` | `roomId/vivaliveRoomId/expectedUpdateTime/requestId/plannedDurationSeconds` |
| `/live-room/v1/manager-session/stop` | 同上 + `liveSessionId/requestId` |
| `/live-room/v1/manager-session/list`、`/statistics`、`/detail` | 场次查询 |
| `/live-program/v1/detail`、`/defaults`、`/save` | 运营开播排期（`businessDate`），非节目编排 |

## 6. 错误码与重试

- `40920` 配置被他人更新：重新读取 `config/detail` 的 `updateTime`，对比差异后再提交，不盲目重试。
- `21006` 登录失效：重新登录后从当前步骤继续。
- HTTP 413 上传过大：检查素材大小/分片。
- 幂等：每个逻辑操作持久化同一 `requestId`；未确认创建结果时禁止重复新建。瞬时网络失败仅在幂等或能确认未成功时重试。

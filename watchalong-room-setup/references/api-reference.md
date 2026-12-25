# 接口清单（重构统一运营后台 · v0.2.0）

**统一基址**：正式 `https://www.vivalive.ai/viva-live-business-admin`，测试 `https://www-test.vivalive.ai/viva-live-business-admin`
**前端核对版本**：线上 `/vivalive-management/` 当前 bundle（核对时文件名为 `index-DB5MXFrn.js`；前端发版 hash 会变，接口路径以业务前缀为准，字段如有疑问可重新拉 `index-*.js` 查 `chat/update`、`hie`、`ey`）。
**统一约定**：所有请求 `POST`；JSON 用 `application/json`；图片 multipart；视频/知识库原始字节 `octet-stream`；同源 `credentials: include`；业务成功 `code == "10000"`，数据在 `data`。

## 1. 认证与目录

| 路径 | 入参 | 用途 |
| --- | --- | --- |
| `/admin-auth/v1/me` | `{}` | 当前登录状态检查 |
| `/admin-auth/v1/login` | `username`、`password` | 登录（正常用已登录的 Ego 页面态） |
| `/live-category/v1/list` | `{}` | 分类目录 `category/name/sortNum` |
| `/live-room/v1/tts/list` | `{}` | TTS 引擎 `ttsUid/name/provider` |
| `/live-room/v1/model/list` | `{}` | 单聊模型 `modelId/name` |
| `/live-room/v1/voice/list` | `{source:"TTS",ttsUid}` 或 `{source:"MODEL",modelId}` | 音色 `voiceId/name/sampleUrl`（TTS 与 MODEL 音色不通用） |
| `/live-room/v1/avatar/labels` | `{types:["role"]}` | 角色标签（真人不用） |
| `/live-room/v1/avatar/list` | `{pageNo,pageSize}` | 已有形象，`items[].mode == "Advanced"` |
| `/live-room/v1/avatar/detail` | `{avatarId}` | 形象资料、音色、视频、aliases |

## 2. 读取（回读验收）

| 路径 | 入参 | 关键返回 |
| --- | --- | --- |
| `/live-room/v1/list` | `{pageNo,pageSize}` | `data.items` 房间列表（含 `roomId/name/userId/enabled`） |
| `/live-room/v1/detail` | `{roomId}` | 运营房字段、`liveState`、`vivaliveRoomId`、`avatarId`、`userId`、`updateTime` |
| `/live-room/v1/config/detail` | `{roomId}` | `configStatus`、`pendingOperation`、`updateTime`、`roomConfig`、`chat*`、`avatarId`、`vivaliveRoomId` |
| `/live-room/v1/agent/detail` | `{roomId}` | `agentScenarioId`、`scenario.config`（camelCase：`allowsSpeech`、`initialTemplateName`、`npcConfig`） |
| `/live-room/v1/avatar/resources` | `{roomId}` | `videos[].resourceId`、`isDefault`、`ttsUid`、`voiceId` |
| `/live-room/v1/task/detail` | `{roomId, requestId}` | 形象创建异步任务状态 `status` / `avatarId` |
| `/live-room/v1/chat/knowledge/detail` | `{roomId, chatAvatarId}`（两者必填） | `{files: [{fileId, fileName, ...}], pendingId}` |

## 3. 素材、数字人与知识库写入

| 路径 | 入参 | 说明 |
| --- | --- | --- |
| `/live-room/v1/material/upload` | 图片：multipart `file/kind/roomId?/orientation?`；视频：原始字节 + 查询 `kind/roomId?/extension` | `kind`：`AVATAR_VIDEO`、`CHAT_VIDEO`、`AVATAR_COVER`、`ROOM_COVER`（仅 JPG/PNG）、`BACKGROUND_VIDEO`（`extension=ts`，`video/mp2t`）。返回 `assetId` |
| `/public-assets/v1/upload` | multipart `file` | 运营展示图、WebP 封面、主播头像，返回 `url`/`cdnUrl` |
| `/live-room/v1/draft/create` | `{requestId}` | 新建干净本地草稿 |
| `/live-room/v1/avatar/create` | `{requestId,purpose:"LIVE",live:{avatarName,profile?,coverAssetId?,abilities:{ttsUid,advanceVoiceUid},videos:[{assetId,name,isDefault}]}}` | 新建直播形象并返回草稿 `roomId`、任务 `requestId` |
| `/live-room/v1/avatar/select` | `{roomId,expectedUpdateTime,avatarId}` | 在草稿上绑定已发布形象（复用形象首选） |
| `/live-room/v1/avatar/update` | `{roomId,expectedUpdateTime,...资料或 abilities}` | 修改形象资料/音色 |
| `/live-room/v1/avatar/step/save` | `{roomId,expectedUpdateTime,avatarId,publish,profile:{avatarName,abilities,...},selection:{initialTemplateName,templates:[{name,document,allowsSpeech}]}}` | 保存模板并发布数字人；`allowsSpeech` 驼峰 |
| `/live-room/v1/chat/update` | `{roomId,expectedUpdateTime,enabled,requestId,modelId?,voiceId?,behavior?:{prompt,enableGreeting,greeting?},chatVideoAssetId?}` | 开通/更新单聊；仅新建单聊传 `chatVideoAssetId` |
| `/live-room/v1/chat/knowledge/upload` | 查询 `roomId,fileName,chatAvatarId`，Body 原始字节（`application/octet-stream`） | **知识库第一步**：上传文件得 `fileId` |
| `/live-room/v1/chat/knowledge/confirm` | `{roomId,chatAvatarId,fileIds:[...],pendingId?}` | **知识库第二步**：确认保存绑定；`fileIds` 合并已有绑定文件 |
| `/live-room/v1/chat/knowledge/delete` | `{roomId,chatAvatarId,fileId}` | 删除已绑定知识库文件 |

## 4. 房间设置、Agent、运营建房

| 路径 | 入参 | 说明 |
| --- | --- | --- |
| `/live-room/v1/room-config/save` | `{roomId,expectedUpdateTime,requestId,roomConfig}` | 无 `vivaliveRoomId` 时保存房间配置 |
| `/live-room/v1/manager-room/update` | 同上 | 已有 `vivaliveRoomId` 时更新房间配置 |
| `/live-room/v1/agent/create` | **查询** `roomId/expectedUpdateTime` + Body | 新建 Agent/scenario |
| `/live-room/v1/agent/update` | **查询** `roomId/expectedUpdateTime` + Body | 更新 Agent/scenario |
| `/live-room/v1/create` | `{draftRoomId,expectedUpdateTime,requestId,...运营字段,avatarId}` | 从草稿建房并自动建立上游房 |
| `/live-room/v1/update` | `{roomId,expectedUpdateTime,vivaliveRoomId,...运营字段,avatarId}`（**不传 requestId**） | 更新已有运营房 |
| `/live-room/v1/publish` / `/live-room/v1/unpublish` | `{roomId}` | 运营上架/下架（非开播/停播） |

### 运营 Body 字段（对齐前端 `hie` 与 `Qe`）

`userId`、`name`、`cover`、`userName`、`userAvatarUrl`、`broadcastMode`、`category`、`featured`、`sortNum`、`enabled`、`vivaliveRoomId`、`avatarId`、`intro`、`introLinks`、`quickComments`、`songRequest{enabled,queueTheme}`、`tags`、`socialLinks[{name,url}]`（以及 create 专属的 `draftRoomId/requestId`、update 专属的 `roomId`）。

限制：
- `intro` ≤ 120 字符；`tags` ≤ 3 个、每个 ≤ 30 字符；`socialLinks[].url` 必须是以 `http(s)://` 开头的合法 URL。
- 背景 `backgroundVideoResolution` 仅接受 `1080x1920` 或 `1920x1080`。

### Agent Body 字段（前端 `ey()`）

`agent_md`、`soul_md`、`programme`、`interactions[{id,instructions}]`、`templates[{name,document,allows_speech}]`、`speech_language`、`speech_emotion_enabled`、`initial_template_name`、`npc_config{enabled,prompt}`。

`speech_language` 取值：`en`、`zh`、`fr`、`es`、`ru`、`de`、`ko`、`ja`、`id`、`vi`。

## 5. 错误码与处理策略（实战总结）

| 错误码 / 现象 | 含义与原因 | 正确处理 |
| --- | --- | --- |
| `21007` 参数错误 | 知识库 detail 漏传 `chatAvatarId`；`ROOM_COVER` 传 WebP；`intro` >120；`tags` >3 或单标签 >30；外链/封面 URL 非法 | 按上方约束预检并修正后重发 |
| `21006` 登录失效 | Ego 浏览器 Cookie 过期 | 在 Ego 内重新登录后重跑 `apply`（断点续跑） |
| `40908 Live room changed` | `expectedUpdateTime` 过期；或草稿因 `create` 失败进入 `SYNCING` 锁定态 | 先重读 `config/detail.updateTime` 重试一次；若草稿已 `SYNCING`/`pendingOperation`，换新草稿（`draft/create` + `avatar/select`）再写 |
| `40920` 配置被他人更新 | 并发会话同时改同一草稿/房间 | 避免多会话并行改同一房间；重读最新版本后合并再提交 |
| `40931 Upstream result must be reconciled before retrying` | 上游建房失败后草稿卡在 `SYNCING` 对账态；平台无公开手动对账接口 | 不要换 requestId 循环重试。确认未落地后，用 `draft/create` + `avatar/select` 复用 `avatarId` 开新草稿重跑 Step2/3 再 `create`（最多一次） |
| `40934` | 单聊音色与单聊模型不匹配（混用了 TTS 音色） | 用 `voice/list {source:"MODEL", modelId}` 选音色 |
| `40943` | 新建单聊未提供单聊底板视频 | 传 `chatVideoAssetId`（`kind=CHAT_VIDEO`，`1v1.mp4`） |
| `50201` | 建房上游暂时失败 | 查 `list`/`config/detail` 确认是否已建；未建且草稿锁定则换新草稿一次 |
| `50209 Knowledge service unavailable` | 知识库服务临时不可用/索引中 | **复用已上传 `fileId`** 重试 `knowledge/confirm`（带最新 `pendingId`，间隔 8 秒，最多 5 次），不重传文件 |
| HTTP 413 | 上传文件超过网关限制 | 压缩/检查素材大小，确认是否传错接口 |

幂等原则：
- `avatar/create`、`chat/update`、`room-config/*`、`live-room/v1/create` 使用基于目标 scope 的确定性 UUID 并持久化；同一逻辑目标重试沿用原 `requestId`。
- `live-room/v1/update` 按前端约定不带 `requestId`。
- 超时或 5xx 后先**读接口核实是否已落地**，再决定是否重发，避免重复建房或重复上传大文件。

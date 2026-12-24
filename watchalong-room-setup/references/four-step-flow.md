# 四步流程与字段映射

统一后台 `https://www.vivalive.ai/vivalive-management/#/room-configuration` 的编辑页分四步。所有写请求 `POST`，JSON 请求 `Content-Type: application/json`，业务成功 `code == "10000"`。每一步完成后回读，再用新的 `updateTime` 进入下一步。

## 0. 预检：实时目录

先读取当次目录，不硬编码：

| 目录 | 接口 | 返回 |
| --- | --- | --- |
| 分类 | `/live-category/v1/list` | `category` 编码、`name`、`sortNum` |
| TTS | `/live-room/v1/tts/list` | `ttsUid`、`name`、`provider` |
| 单聊模型 | `/live-room/v1/model/list`（`{}`） | `modelId`、`name` |
| 音色 | `/live-room/v1/voice/list` | `{source:"TTS", ttsUid}` 或 `{source:"MODEL", modelId}` → `voiceId`、`name`、`sampleUrl` |
| 已有形象 | `/live-room/v1/avatar/list` | `pageNo`、`pageSize`、`items`、`hasMore`；筛 `mode == "Advanced"` |
| 角色标签 | `/live-room/v1/avatar/labels` | `{types:["role"]}` |

本次实测环境快照（仅作对照，实时为准）：7 个分类（含 `learn-with-me` = Learn With Me）、4 个 TTS（`hithink v2.7` → `ttsUid: AFG7Y4z5GFfGK9Ej`）、4 个单聊模型（`GPT-5.5` → `modelId: XdYMSGJHrG43FP11`）、72 个 hithink 音色（如 `Alice - Clear, Engaging Educator(hithink)` → `voiceId: 77d3ff6753dd44b3bf6300559751c233`）。

## 1. 数字人信息

### 新建直播形象

1. 上传底板：`POST /live-room/v1/material/upload`，`kind=AVATAR_VIDEO`，原始 Blob + 查询参数 `kind/roomId?/extension`，Content-Type 按扩展名（`video/mp4` 等）。返回 `assetId`（形如 `fm-xxxx`）。
2. 上传可选头像：同一路由，multipart 字段 `file/kind=AVATAR_COVER/roomId?`。返回 `assetId` 与 `url`。
3. 创建：`POST /live-room/v1/avatar/create`
   ```json
   {"requestId":"<uuid>","purpose":"LIVE","live":{"avatarName":"Chloe Lin","profile":"...","coverAssetId":"<AVATAR_COVER assetId>","abilities":{"ttsUid":"<ttsUid>","advanceVoiceUid":"<voiceId>"},"videos":[{"assetId":"<AVATAR_VIDEO assetId>","name":"...","isDefault":true}]}}
   ```
   返回本地草稿 `roomId` 与 `requestId`。
4. 轮询 `POST /live-room/v1/task/detail`（`{roomId, requestId}`）直到 `COMPLETED`，取得 `avatarId`。失败状态：`FAILED` / `TIMEOUT`。
5. 读取 `POST /live-room/v1/avatar/resources`（`{roomId}`）拿到 `videos[].resourceId`（大写 ULID 形如 `01MAH...`）与 `isDefault`。
6. 发布数字人并保存模板：`POST /live-room/v1/avatar/step/save`
   ```json
   {"roomId":"...","expectedUpdateTime":123,"avatarId":"avatar_...","publish":true,
    "profile":{"avatarName":"...","roomId":"...","expectedUpdateTime":123},
    "selection":{"initialTemplateCategory":"<默认 resourceId>",
      "templates":[{"name":"<resourceId>","document":"底板说明","allowsSpeech":true}]}}
   ```
   注意 `selection.templates[].name` 是 `resourceId`，`selection` 里字段名是驼峰 `allowsSpeech`（与 Agent 接口的 `allows_speech` 不同）。

### 追加底板（可选）

- 上传：`POST /live-room/v1/avatar/video/upload`，原始二进制 + 查询参数 `roomId/expectedUpdateTime/extension`，返回转码任务。
- 轮询：`POST /live-room/v1/avatar/video/task`（`{roomId, taskId}`），`SUCCESS` 需同时有 `resourceId` 并回读 `avatar/resources` 确认。
- 设默认/删除：`POST /live-room/v1/avatar/video/update`（`{roomId, expectedUpdateTime, action:"DEFAULT"|"DELETE", resourceId}`）。批量新建优先保持默认资源。

### 复用已发布形象

`POST /live-room/v1/draft/create`（`{requestId}`）得到本地草稿 `roomId`，再 `POST /live-room/v1/avatar/select`（`{roomId, expectedUpdateTime, avatarId}`）。共享形象的资料、音色、视频发布可能影响其他房间，修改前确认影响范围。

角色标签 `roles`（Pet/Cartoon）是后端给 lipsync 做的优化，真人主播形象留空不选。

### 修改形象资料/音色

`POST /live-room/v1/avatar/update`（`roomId/expectedUpdateTime` + 要改的字段，音色用 `abilities:{ttsUid, advanceVoiceUid}`）。

## 2. 直播间参数

1. 封面：`material/upload`，multipart `file/kind=ROOM_COVER/roomId/orientation=PORTRAIT`。返回 `assetId`（OSS URL）与 `url`。
2. 背景：`material/upload`，`kind=BACKGROUND_VIDEO`，原始 Blob（`video/mp2t`）+ 查询参数 `kind/roomId/extension=ts`。返回 `assetId`（形如 `vih/material/ops_admin/video/...ts`）与 `url`。
3. 单聊（可选）：`POST /live-room/v1/chat/update`
   ```json
   {"roomId":"...","expectedUpdateTime":123,"enabled":true,"requestId":"<uuid>","modelId":"<modelId>","voiceId":"<voiceId>"}
   ```
   回读 `config/detail` 的 `chatEnabled`、`chatStatus`、`chatAvatarId`、`chatModelId`。本次实测后台自动创建 `chatAvatarId`，`chatStatus: COMPLETED`。
4. 保存房间配置：`POST /live-room/v1/room-config/save`（无上游房）或 `/live-room/v1/manager-room/update`（已有 `vivaliveRoomId`）
   ```json
   {"roomId":"...","expectedUpdateTime":123,"requestId":"<uuid>",
    "roomConfig":{"roomType":"LOCAL","hostName":"Chloe Lin","name":"AI Learning Roadmap with Chloe",
      "covers":[{"assetId":"<封面 assetId>","orientation":"PORTRAIT"}],
      "backgroundAssetIds":["<背景 assetId>"],"backgroundVideoResolution":"1080x1920","singingAssetId":null}}
   ```
   已有房间需先读取当前 `roomConfig` 并保留未要求修改的其他资源。`backgroundVideoResolution` 由素材实际方向决定（竖屏 `1080x1920`）。

## 3. Agent 配置

用当前数字人资源生成模板，再提交：

- 新建：`POST /live-room/v1/agent/create?roomId=<roomId>&expectedUpdateTime=<updateTime>`（查询参数，不在 Body）
- 更新（已有 scenario）：`POST /live-room/v1/agent/update?roomId=...&expectedUpdateTime=...`

Body（`Jb()` 结构）：

```json
{
  "agent_md": "主播行为指令",
  "soul_md": "主播人设",
  "programme": "Default watch-along format: no programme schedule...",
  "interactions": [{"id": "song_request", "instructions": "..."}],
  "templates": [{"name": "<resourceId>", "document": "底板说明", "allows_speech": true}],
  "speech_language": "en",
  "speech_emotion_enabled": false,
  "initial_template_category": "<默认 resourceId>",
  "npc_config": {"enabled": false, "prompt": ""}
}
```

- `agent_md` 只写人设、行为边界和安全规则，不写语种和互动规则；语种由 `speech_language` 直接选，互动能力写在 `interactions`（每条 `id` + `instructions`）。
- `speech_emotion_enabled` 默认开启（`true`），无特殊要求不要关闭。
- `interactions` 陪看默认为 `[]`（不预设互动指令）；`npc_config` 默认关闭、提示词为空。
- `speech_language` 取值：`en`、`zh`、`fr`、`es`、`ru`、`de`、`ko`、`ja`、`id`、`vi`。
- `templates[].name` 必须是资源 `resourceId`；`initial_template_category` 必须是唯一默认底板的 `resourceId`。
- 回读 `agent/detail` 的 camelCase 字段：`agentMd`、`soulMd`、`programme`、`interactions`、`templates[].name`、`speechLanguage`、`speechEmotionEnabled`、`npcConfig`、`initialTemplateCategory`，并核对 `agentScenarioId` 非空。

## 4. 运营配置与建房

1. 主播头像上传公共素材：`POST /public-assets/v1/upload`，multipart `file`，返回 `url`。
2. 建房：`POST /live-room/v1/create`
   ```json
   {"draftRoomId":"<草稿 roomId>","expectedUpdateTime":123,"requestId":"<uuid>",
    "userId":"<团队名单分配的唯一 userId>","name":"AI Learning Roadmap with Chloe",
    "cover":"<展示封面 url>","userName":"Chloe Lin","userAvatarUrl":"<主播头像 url>",
    "broadcastMode":"CLICK","category":"learn-with-me","featured":false,"sortNum":100,"enabled":true,
    "vivaliveRoomId":"<上游房 ID>","avatarId":"<直播形象 ID>",
    "intro":"...","introLinks":[],"quickComments":[],
    "songRequest":{"enabled":false,"queueTheme":"DEFAULT"},
    "tags":["Learn With Me","AI Learning","Watch Together"],"socialLinks":[]}
   ```
   - `broadcastMode`：`CLICK`（点击开播）或 `SCHEDULED`。
   - `tags` 最多 3 个、每项 ≤ 30 字。
   - `songRequest.queueTheme`：`DEFAULT` 有底板、`TRANSPARENT` 无底板。
   - 建房成功后新后台建立上游房并关联直播形象与单聊信息，`vivaliveRoomId` 以回读为准。
3. 更新已有房：`POST /live-room/v1/update`（`roomId/expectedUpdateTime/vivaliveRoomId` + 同上运营字段）。
4. 运营启用/停用：`POST /live-room/v1/publish` / `/live-room/v1/unpublish`（`{roomId}`）。与直播开播 `manager-session/start` 无关。

## 验收回读

依次读取并比对：

| 接口 | 关键字段 |
| --- | --- |
| `/live-room/v1/config/detail` | `configStatus`（`READY`）、`updateTime`、`roomConfig`、`materials`、`chatEnabled`、`chatStatus`、`chatAvatarId`、`agentId`、`vivaliveRoomId`、`avatarId` |
| `/live-room/v1/agent/detail` | `agentScenarioId`、`scenario.config`（camelCase）、`templates[].name == resourceId`、`initialTemplateCategory`、`npcConfig` |
| `/live-room/v1/detail` | `name`、`category`、`enabled`、`liveState`（`CREATED` 为未开播）、`broadcastMode`、`tags`、`intro`、`userId`、`cover`、`userAvatarUrl` |
| `/live-room/v1/avatar/resources` | `avatarId`、`ttsUid`、`voiceId`、`videos[].resourceId`、`isDefault` |

## 新旧字段差异速查

| 项 | 旧四平台 | 新统一后台 |
| --- | --- | --- |
| 运营 `avatarId` | 1V1 形象 ID | 直播形象 ID（`chatAvatarId` 另存单聊形象） |
| 模板名 | 可读别名/模板名 | 资源 `resourceId` |
| 默认底板 | — | `initial_template_category == 唯一 isDefault 的 resourceId` |
| 背景规格 | 720×1280 | 1080×1920（竖屏）或 1920×1080（横屏） |
| 上游房 | Manager 单独配置 | 新后台自动建立，`vivaliveRoomId` 回读 |
| Agent | FastDH 独立创建 | 同一后台 `agent/create`，`agentScenarioId` 关联 |

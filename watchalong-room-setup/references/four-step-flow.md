# 四步流程与字段映射（v0.2.0 实测校正版）

统一后台编辑页 `…/vivalive-management/#/room-configuration` 分四步。接口基址 `/viva-live-business-admin`（正式域 `https://www.vivalive.ai`，测试域 `https://www-test.vivalive.ai`）。除特别说明外全部 `POST`；JSON 请求 `Content-Type: application/json`；业务成功 `code == "10000"`，数据在 `data`。

> 本 Skill 主链路已由 `scripts/ego_runner.js` 固化执行；本文件供理解字段含义与人工排障对照。字段名与线上前端 bundle（`index-DB5MXFrn.js`）核对一致。

## 0. 预检：实时目录与幂等准备

先实时读取目录，不硬编码模型/音色/分类 ID：

| 目录 | 接口 | 入参 / 返回 |
| --- | --- | --- |
| 分类 | `/live-category/v1/list` | `{}` → `category`、`name`、`sortNum`（知识陪看常用 `learn-with-me`，不在目录时回退 `learn-with-me` 或第一项） |
| TTS | `/live-room/v1/tts/list` | `{}` → `ttsUid`、`name`、`provider`（主直播通常用 `hithink`） |
| 单聊模型 | `/live-room/v1/model/list` | `{}` → `modelId`、`name`（默认匹配 `GPT-5.5`） |
| 主直播音色 | `/live-room/v1/voice/list` | `{source:"TTS", ttsUid}` → `voiceId`、`name` |
| 单聊音色 | `/live-room/v1/voice/list` | `{source:"MODEL", modelId}` → `voiceId`、`name`（**必须与单聊模型匹配**，否则报 `40934`） |

主音色（如 `Brian - Deep, Resonant and Comforting(hithink)`）与单聊 MODEL 音色的 `voiceId` 是两套体系；脚本按音色名称 `-` 前的前缀（如 `Brian`）在 MODEL 音色列表里匹配同名前缀音色。

## 1. 数字人信息（Step 1）

### 路径 A：复用已发布形象（推荐用于换新草稿 / 恢复草稿卡死）

1. `POST /live-room/v1/draft/create`，Body `{"requestId": "<uuid>"}` → 返回草稿 `roomId`。
2. 读取 `config/detail` 拿 `updateTime`。
3. `POST /live-room/v1/avatar/select`，Body `{"roomId": "...", "expectedUpdateTime": ..., "avatarId": "avatar_..."}`。
4. 轮询 `config/detail` 直到 `avatarId` 一致（约数秒内）。**跳过约 3 分钟的底板上传与建模**。

### 路径 B：新建直播形象

1. 上传主底板：`POST /live-room/v1/material/upload?kind=AVATAR_VIDEO&extension=mp4`（不带 `roomId`，原始字节 Body，`Content-Type: video/mp4`）→ `assetId`。也可先 `draft/create` 再带 `roomId` 上传。
2. 可选头像：`material/upload` multipart，字段 `file`、`kind=AVATAR_COVER` → `assetId`。
3. 创建形象：
   ```
   POST /live-room/v1/avatar/create
   {
     "requestId": "<确定性 uuid>",
     "purpose": "LIVE",
     "live": {
       "avatarName": "<主播名>",
       "profile": "<intro>",
       "coverAssetId": "<可选>",
       "abilities": {"ttsUid": "<ttsUid>", "advanceVoiceUid": "<voiceId>"},
       "videos": [{"assetId": "<AVATAR_VIDEO assetId>", "name": "xxx.mp4", "isDefault": true}]
     }
   }
   ```
   返回草稿 `roomId` 与 `requestId`。**把 `requestId` 和草稿 `roomId` 持久化到 `setup_state.json`**，轮询超时后重跑只继续查 `task/detail`，绝不重复 `avatar/create`。
4. 轮询 `POST /live-room/v1/task/detail`（`{roomId, requestId}`）直到 `status == "COMPLETED"`（或返回 `avatarId`），拿到 `avatarId`。`FAILED`/`TIMEOUT` 为失败。
5. `POST /live-room/v1/avatar/resources`（`{roomId}`）→ `videos[]`，按 `isDefault` 降序排列，取 `resourceId`（如 `01MAH...`）。
6. 保存并发布：`POST /live-room/v1/avatar/step/save`
   ```json
   {
     "roomId": "...", "expectedUpdateTime": 123, "avatarId": "avatar_...", "publish": true,
     "profile": {
       "avatarName": "<主播名>",
       "description": "<简介，可选>",
       "abilities": {"ttsUid": "<ttsUid>", "advanceVoiceUid": "<voiceId>"},
       "roomId": "...", "expectedUpdateTime": 123
     },
     "selection": {
       "initialTemplateName": "<默认底板 resourceId>",
       "templates": [{"name": "<resourceId>", "document": "底板说明", "allowsSpeech": false}]
     }
   }
   ```
   **关键口径**：
   - 新版前端 `selection` 用 **`initialTemplateName`**（对应 Agent 的 `initial_template_name`），不再是 `initialTemplateCategory`。
   - `selection.templates[].name` 是 `resourceId`（不是别名）；`allowsSpeech` 是**驼峰**，陪看固定 **`false`**。
   - `profile.abilities` 要带上，避免发布时漏掉 TTS 配置。

角色标签 `roles`（Pet/Cartoon）仅用于非真人形象，真人主播留空。

## 2. 直播间参数（Step 2）

### 2.1 封面上传（对接封面独立 Skill）

- `material/upload` 的 `kind=ROOM_COVER`（multipart `file`、`kind=ROOM_COVER`、`roomId`、`orientation=PORTRAIT`）**只收 JPG/PNG**，WebP 会报 `21007`。
  - 若封面 Skill 交付的是 `.webp`，脚本自动用 macOS `sips`（或 `ffmpeg`）转为 `.setup_tmp/<原名>_upload.jpg` 再上传，结果用于 `roomConfig.covers[].assetId`。
- 运营列表卡片封面 `cover` 走 `POST /public-assets/v1/upload`（multipart `file`）返回 CDN `url`（WebP 可直接传）；若封面 Skill 已提供 `cover_cdn_url`，直接用该 URL，跳过运营封面上传。

### 2.2 背景视频上传

- `POST /live-room/v1/material/upload?kind=BACKGROUND_VIDEO&roomId=<草稿ID>&extension=ts`，原始字节 Body，`Content-Type: video/mp2t` → `assetId`。
- 大文件（100–300MB）用页面内后台 Promise 上传（见 [ego-operations.md](ego-operations.md)），并按 sha256 缓存 `assetId`，避免失败重传。
- `backgroundVideoResolution` 只接受 `1080x1920` 或 `1920x1080`（即使上传的是 720×1280 TS，也填 `1080x1920` 竖屏）。

### 2.3 单聊开通/更新与必备知识库（两步绑定）

1. 调用 `POST /live-room/v1/chat/update`（前端对应函数 `chat(e, t, n, r, o, a)`）：
   ```json
   {
     "roomId": "...", "expectedUpdateTime": 123, "enabled": true, "requestId": "<uuid>",
     "modelId": "<单聊模型 modelId>",
     "voiceId": "<该 MODEL 音色列表里的 voiceId>",
     "behavior": {
       "prompt": "<chat_prompt.md 正文>",
       "enableGreeting": true,
       "greeting": "<英文开场白，≤400 字符>"
     },
     "chatVideoAssetId": "<kind=CHAT_VIDEO 上传的 assetId；仅当前无 chatAvatarId 时传>"
   }
   ```
   - **新建单聊**（`config/detail.chatAvatarId` 为空）必须带 `chatVideoAssetId`，素材类型 `CHAT_VIDEO`（默认取 `1_数字人信息/1v1.mp4`），缺失会报 `40943`。
   - **已有 `chatAvatarId`** 的单聊更新不传 `chatVideoAssetId`（前端原逻辑：`chatVideoAssetId: t && !e.chatAvatarId ? o : void 0`）。
2. 轮询 `config/detail` 直到 `chatAvatarId` 非空且 `chatStatus == "COMPLETED"`（失败状态 `FAILED`），记录 `chatAvatarId`。

3. **知识库第一步：查询已绑定与上传文件**
   - 查绑定：`POST /live-room/v1/chat/knowledge/detail`，Body `{"roomId": "...", "chatAvatarId": "..."}`（**必须带 `chatAvatarId`**，否则报 `21007`）→ `{files: [{fileId, fileName}], pendingId}`。
   - 上传文件：
     ```
     POST /live-room/v1/chat/knowledge/upload?roomId=<roomId>&fileName=<URL编码文件名>&chatAvatarId=<chatAvatarId>
     Content-Type: application/octet-stream
     Body: <文件原始字节>
     ```
     → 返回 `{"fileId": "file_..."}`。支持的扩展名：`TXT/MD/DOC/DOCX/PDF`，单个非空且 ≤100 MB，单房总文件数 ≤100 个。
   - 脚本按文件 sha256 在 `setup_state.json` 里缓存 `fileId`，重跑不会重复上传。

4. **知识库第二步：保存确认（confirm，绝不能漏）**
   - 再查一次 `chat/knowledge/detail` 拿最新 `pendingId` 与已绑定 `files`。
   - 请求：
     ```
     POST /live-room/v1/chat/knowledge/confirm
     {"roomId": "...", "chatAvatarId": "...", "fileIds": ["<本次新上传的 fileId>", "<原有已绑定的 fileId>..."], "pendingId": "<若 detail 返回了非空 pendingId 则带上>"}
     ```
   - **为什么要合并原有 `fileIds`**：`confirm` 语义与 `pendingId` 关联，合并原有已提交 `fileIds` 可确保新旧文件都在绑定集合中、不丢已传文件（前端去重逻辑同理）。
   - **`50209 Knowledge service unavailable`**：属于知识库服务临时不可用（或后台解析未就绪）。**复用同一组 `fileIds` 与刷新后的 `pendingId` 重试 `confirm`**（间隔 8 秒，最多 5 次），**禁止重新 upload**。
5. 回读校验：等待约 3 秒后再次请求 `chat/knowledge/detail`，确认本次上传的 `fileId`（或 `fileName`）出现在 `files` 列表中。

### 2.4 保存房间配置 `roomConfig`

- 无 `vivaliveRoomId`：`POST /live-room/v1/room-config/save`
- 已有 `vivaliveRoomId`：`POST /live-room/v1/manager-room/update`
```json
{
  "roomId": "...", "expectedUpdateTime": 123, "requestId": "<uuid>",
  "roomConfig": {
    "roomType": "LOCAL", "hostName": "<主播名>", "name": "<直播间标题>",
    "covers": [{"assetId": "<ROOM_COVER 返回的 assetId>", "orientation": "PORTRAIT"}],
    "backgroundAssetIds": ["<背景 assetId>"],
    "backgroundVideoResolution": "1080x1920",
    "singingAssetId": null
  }
}
```
先读 `config/detail.roomConfig` 并保留未改字段。若已有上游房的 `manager-room/update` 因内部 `name` 与运营 `name` 历史差异报 `40908`，记录到问题清单继续（对外卡片标题由第 4 步 `live-room/v1/update` 的 `name` 决定）。若当前房间处于草稿对账锁定态（`40908 Live room changed`），在干净新草稿上重跑本步即可。

## 3. Agent 配置（Step 3）

- 先读 `agent/detail` 判断是新建还是更新：
  - 无 scenario → `POST /live-room/v1/agent/create?roomId=<id>&expectedUpdateTime=<ut>`
  - 已有 scenario → `POST /live-room/v1/agent/update?roomId=<id>&expectedUpdateTime=<ut>`
- 注意：`roomId` 与 `expectedUpdateTime` 放**查询参数**，不放 Body。

Body（与前端 `ey()` 函数一致）：

```json
{
  "agent_md": "<agents_md.md 正文>",
  "soul_md": "<soul_md.md 正文>",
  "programme": "<节奏说明，含少接纯感叹弹幕、不编造画面>",
  "interactions": [],
  "templates": [{"name": "<resourceId>", "document": "底板说明", "allows_speech": false}],
  "speech_language": "en",
  "speech_emotion_enabled": true,
  "initial_template_name": "<默认底板 resourceId>",
  "npc_config": {"enabled": true, "prompt": "<npc_prompt.md 正文>"}
}
```

- `templates[].name` 与 `initial_template_name` 均为 `resourceId`；`allows_speech`（下划线）陪看固定 `false`。
- 回读 `agent/detail` 返回 camelCase：`scenario.config.templates[].allowsSpeech`、`initialTemplateName`、`npcConfig: {enabled, prompt}`。

## 4. 运营配置与建房（Step 4）

1. 主播头像：`POST /public-assets/v1/upload`（multipart `file`）→ `url`；封面原图（若本地有且未给 `cover_cdn_url`）也传一次拿 `url`。
2. `userId`：优先 `--user-id` / `room.json.user_id` / 已有房原 `userId`；都没有时生成未在 `live-room/v1/list` 中占用的 16 位随机 hex 并持久化到 `setup_state.json`。
3. 新建运营房：`POST /live-room/v1/create`
   ```json
   {
     "draftRoomId": "<当前草稿 roomId>", "expectedUpdateTime": 123, "requestId": "<uuid>",
     "userId": "<16位hex>", "name": "<运营标题（建议英文）>",
     "cover": "<封面 CDN url>", "userName": "<主播名>", "userAvatarUrl": "<主播头像 url>",
     "broadcastMode": "CLICK", "category": "learn-with-me", "featured": false, "sortNum": 100, "enabled": false,
     "avatarId": "<直播 avatarId>",
     "intro": "<≤120 字符>", "introLinks": [], "quickComments": [],
     "songRequest": {"enabled": false, "queueTheme": "DEFAULT"},
     "tags": ["Tag1", "Tag2"], "socialLinks": [{"name": "...", "url": "<陪看外链>"}]
   }
   ```
   - **必须显式传 `avatarId`（直播形象 ID）**：不传时后端有时会把 `detail.avatarId` 写成 `chatAvatarId`。
   - `intro` ≤120 字符、`tags` 1–3 个且每个 ≤30 字符、`socialLinks` 非空且 URL 合法，否则容易报 `21007`。
4. 更新已有运营房：`POST /live-room/v1/update`
   - Body 在以上运营字段基础上改为 `roomId` + `expectedUpdateTime` + `vivaliveRoomId`（字符串），**不传 `requestId`、不传 `draftRoomId`**（与前端一致）。
   - 遇 `40908` 重新读一次 `expectedUpdateTime` 后重试一次。
5. 上下架对齐：`POST /live-room/v1/publish` 或 `/unpublish`（`{roomId}`）确保 `enabled` 与目标一致。
6. **草稿卡死恢复（`40931` / `SYNCING`）**：
   - 若 `create` 返回 `40931 Upstream result must be reconciled before retrying`、`50201`，或 `config/detail.configStatus == "SYNCING"` / 存在 `pendingOperation`：不要循环重试或换 `requestId` 硬刚（实测后台无公开手动对账接口）。
   - 先查 `config/detail.vivaliveRoomId` 和 `live-room/v1/list` 确认是否其实已建成功；未成功则 `draft/create` + `avatar/select` 复用 `avatarId` 开一个新干净草稿，在新草稿重跑 Step 2 与 Step 3，再执行一次 `create`（最多重试一次换新草稿）。

## 验收回读对照

| 接口 | 核对点 |
| --- | --- |
| `/live-room/v1/config/detail` | `configStatus`、`chatStatus == "COMPLETED"`、`chatAvatarId`、`avatarId`、`vivaliveRoomId`、`roomConfig.covers` |
| `/live-room/v1/agent/detail` | `scenario.config.templates[].allowsSpeech == false`、`initialTemplateName`、`npcConfig`、`speechLanguage` |
| `/live-room/v1/detail` | `name`、`category`、`enabled`、`liveState`（`CREATED` = 未开播）、`tags`、`intro`、`cover`、`socialLinks` |
| `/live-room/v1/chat/knowledge/detail` | `files` 非空、包含上传的知识库文件名/fileId |

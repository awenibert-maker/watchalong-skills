# 四步骤资产目录规范

新配置的直播间**不再分四个旧平台目录**，改为按新平台的四步骤组织，每个资产标注归属哪一步。

## 目录结构

```
MMDD_陪看_主播名/
  room.json                 # 配置包（含 programme / npc_enabled / allows_speech 等）
  1_数字人信息/              # 主直播数字人视频底板（陪看底板.mp4）+ 1v1.mp4（CHAT_VIDEO）+ 可选 avatar 图片
  2_直播间参数/              # 竖屏封面（封面独立 Skill 交付）+ 画中画背景视频（TS）
  3_Agent配置/              # soul_md.md / agents_md.md / chat_prompt.md / npc_prompt.md / Room_Knowledge.md
  4_运营配置与建房/          # 主播头像；简介/标签/外链/分类在 room.json 中
  setup_state.json          # 由下游 setup Skill 生成的断点/幂等状态（gen 不创建）
```

## 必备项清单

| 步骤 | 资产 | 是否必备 | 规格 / 来源 |
|---|---|---|---|
| 1 数字人信息 | 数字人视频底板（主直播） | 必备 | MP4 / MOV / WebM，非空（建议 1280×720 或 720×1280） |
| 1 数字人信息 | 1v1 单聊视频底板 `1v1.mp4` | 开启单聊且新建房间时必备 | `CHAT_VIDEO` 类型上传；新建单聊（无 `chatAvatarId`）缺它会报 `40943`。可与主直播底板同源或独立 1v1 底板 |
| 1 数字人信息 | avatar 图片 / 封面底图 | 可选 | JPEG / PNG / WebP，≤ 5 MB（不单独上传时会用底板首帧） |
| 2 直播间参数 | 竖屏封面 | 必备（外部封面 Skill 交付） | 500×700（5:7）WebP + 同名 JPG（或 PNG）；≤ 2 MB；标题顶端 ≥14%，无左下箭头/放大圈。封面 Skill 若已上传并给出 `cover_cdn_url`（WebP cdn URL），本地至少有 JPG 供 `roomConfig.covers` 绑定；只有 WebP 时 setup 会自动转一份 JPG 用于内部绑定 |
| 2 直播间参数 | 画中画背景视频 | 陪看必备 | MPEG-TS，H.264 + AAC（720×1280 或 1080×1920，保原声与原画居中） |
| 3 Agent 配置 | `soul_md.md` / `agents_md.md` | 必备 | 由 Skill 1 按真实人设口径生成 |
| 3 Agent 配置 | `chat_prompt.md` | 必备 | 1v1 单聊提示词，由 Skill 1 生成（含身份与画面绕过口径） |
| 3 Agent 配置 | `npc_prompt.md` | 必备 | NPC 暖场提示词（60% 主播 + 40% 氛围），由 Skill 1 生成 |
| 3 Agent 配置 | 单聊知识库文件 | **所有房间必备** | 默认 `3_Agent配置/Room_Knowledge.md`（也可 `.txt/.doc/.docx/.pdf`），非空 ≤100 MB；由 Skill 1 生成 |
| 4 运营配置与建房 | 主播头像 | 必备 | JPG/PNG/WebP（建议 600×900 正面半身，≤ 2 MB） |
| room.json | 标签 / 简介 / 陪看外链 | 陪看外链必备 | 从选题总表读取；`intro` ≤120 字符；`tags` ≤3 个且每个 ≤30 字符 |

## 封面独立 Skill 对接约定

封面制作由用户单独的封面 Skill 完成，gen 和 setup 都不内置封面绘图提示词，双方只约定交接接口：

1. **文件交接（默认）**：封面 Skill 把最终封面写入 `2_直播间参数/`（如 `封面_<主题>_直播封面_500x700.webp` 与同名 `.jpg`）。
2. **URL 交接（可选加速）**：封面 Skill 若已把 WebP 上传到 `cdn.vivalive.ai`，可直接把 URL 写进 `room.json` 的 `cover_cdn_url`（或 `assets["2_直播间参数"]["竖屏封面"].cdnUrl`），setup 直接用作运营 `cover`，不再重复上传运营封面。

## 缺项处理

任一必备项缺失时，本 Skill 明确列出「缺哪几项、应放哪个步骤目录」，向用户提问补齐，补齐后复检。可用 `scripts/check_assets.py <房间目录>` 做本地齐全性与违禁人设表述检查。

## 资产标注

每个资产在 `room.json` 的 `assets` 中以「步骤 → 资产项 → `{path, usage, ...}`」结构记录（如 `AVATAR_VIDEO`、`CHAT_VIDEO`、`ROOM_COVER`、`BACKGROUND_VIDEO`、`chat/knowledge`），供 Skill 2 上传时对应接口类型。`1_数字人信息/1v1.mp4` 若存在则标注 `CHAT_VIDEO` 用于 1v1 底板上传。

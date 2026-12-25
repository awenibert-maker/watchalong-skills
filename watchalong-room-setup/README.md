# 陪看类直播间配置 Skill（部署执行）

版本 **0.2.0**。读取 `watchalong-content-gen` 产出的 `room.json` 与四步资产目录，并对接**封面独立 Skill** 的交付物，在 VivaLive 重构统一运营后台（`vivalive-management` 的 `room-configuration`）完成部署与回读验收。

## 0.2.0 主要变化

- **单聊知识库改为必备**，并完整实现平台两步绑定：`chat/knowledge/upload` → `chat/knowledge/confirm`（合并已有 `fileIds`、携带 `pendingId` 重试 `50209`）→ 回读校验。
- **封面解耦给独立封面 Skill**：支持本地 JPG/PNG/WebP（WebP 自动转 JPG 供 `ROOM_COVER` 使用）或 `cover_cdn_url` 直接作为运营封面。
- **陪看「允许口播」默认强制关闭**：`avatar/step/save` 的 `allowsSpeech: false` 与 Agent 的 `allows_speech: false`，同时适配新版 `initialTemplateName` / `initial_template_name`。
- **补齐单聊与 NPC 实战参数**：新建单聊自动带 `CHAT_VIDEO`（`chatVideoAssetId`）防 `40943`；`behavior` 提交单聊提示词与开场白；单聊音色按 `source: "MODEL"` 匹配防 `40934`；`npc_config` 提交 `npc_prompt.md`（默认开启）。
- **工程化重构，减少冗杂与重复踩坑**：新增 Python 预检/计划器 + 单个 JS 执行器 + `setup_state.json` 幂等状态机；大文件改为页面内后台 Promise 上传（绕开 `p.fetch` 只收字符串和 `evaluate` 超时限制）；草稿 `40931/SYNCING` 自动通过 `draft/create` + `avatar/select` 换新草稿恢复（最多一次）。

## 目录

```
watchalong-room-setup/
  SKILL.md
  VERSION                  # 0.2.0
  README.md
  references/
    four-step-flow.md      # 四步流程、字段、知识库两步、请求体
    api-reference.md       # 接口清单、错误码与处理策略、幂等
    ego-operations.md      # Ego Lite 操作要点、后台 Promise 上传、常见坑
  scripts/
    room_setup.py          # 主 CLI：check / plan / apply
    room_setup_lib.py      # 离线预检、资产解析、封面 WebP->JPG、确定性 requestId
    ego_runner.js          # 在 ego-browser nodejs 内运行的全流程执行器
    check_media.py         # 背景 TS / 封面规格检查（支持 WebP / 500x700）
    credentials.py         # 本机凭据模板（不用于主链路，不进仓库）
  agents/openai.yaml
  credentials.example.json
```

## 使用

前置：本机已安装 `ego-browser`，并在 Ego 浏览器内登录目标环境（正式 `www.vivalive.ai` 或测试 `www-test.vivalive.ai`）运营后台。若 `.agents/skills/` 需要发现本 Skill，建立符号链接指向本目录。

```bash
# 离线预检（检查知识库、封面、1v1 底板、intro/tags、人设是否自称虚构等）
python3 scripts/room_setup.py check <房间目录>

# 生成执行计划 setup_plan.json（不访问网络）
python3 scripts/room_setup.py plan <房间目录>

# 执行部署（正式环境示例；测试环境用 --env test）
python3 scripts/room_setup.py apply <房间目录> --env prod --enabled false

# 在已有运营房上更新（不新建房、不重建形象）
python3 scripts/room_setup.py apply <房间目录> --env prod --room-id <运营roomId>

# 媒体规格单独检查
python3 scripts/check_media.py <背景.ts> <封面.jpg或.webp>
```

说明：
- `setup_state.json`、`setup_plan.json`、`.setup_tmp/`、回写的 `room.json` 与 `4_运营配置与建房/` 快照都在业务房间目录中，不进入本 Skill 仓库。
- 运营 `enabled` 默认取 `room.json.enabled`（默认 `false`），可用 `--enabled true` 覆盖。运营启用不等于开播。

真实账号、Cookie、Token、真实房间 ID 不写入本目录。

# 陪看类直播间配置 Skill（部署执行）

版本 0.1.0。读取 `watchalong-content-gen` 产出的 `room.json` 与四步资产目录，在重构后的 VivaLive 统一运营后台（`vivalive-management` 的 `room-configuration`）完成部署与回读验收。

与 `watchalong-content-gen`（内容生成 Skill）配套，二者通过配置包交接。四步流程、接口清单、Ego 操作要点复用自实测的 `watchalong-live-config-refactor`。

## 流程

1. 检查每个本地配置资产是否齐全、识别所属分类，弹出提问：正式环境 / 测试环境。
2. 开始配置，按四步骤顺序执行（数字人信息 → 直播间参数 → Agent 配置 → 运营配置与建房）；**遇到什么问题先报出来，但流程继续走**，问题汇总到问题清单。
3. 回读验收，输出状态快照与结果清单（含问题清单）。

## 目录

```
watchalong-room-setup/
  SKILL.md
  VERSION
  README.md
  references/
    four-step-flow.md      # 四步流程、字段、请求体、新旧差异
    api-reference.md       # 接口清单、错误码、幂等
    ego-operations.md      # Ego Lite 操作要点与常见坑
  scripts/
    check_media.py         # 背景 TS / 封面规格检查
    credentials.py         # 本机凭据模板（不进仓库）
  agents/openai.yaml
  credentials.example.json
```

## 使用

1. 在 `.agents/skills/` 下建立符号链接 `watchalong-room-setup` 指向本目录。
2. 准备 `room.json` 与四步资产目录（由 `watchalong-content-gen` 生成）。
3. 上传前跑 `python3 scripts/check_media.py <背景.ts> <封面.jpg>`。
4. 用 Ego Lite 打开已登录的目标环境运营后台，按 `SKILL.md` 与 `references/four-step-flow.md` 串行执行四步，每步回读。
5. 保存回读状态快照与问题清单。

真实账号、Cookie、Token、房间 ID 不写入可分发目录；凭据仅留在会话或本机用户目录。

# 陪看类直播间生成 Skill（内容生成）

版本 0.2.0。当用户说「我要配置陪看类直播间」时运行本 Skill，产出可审阅的 `room.json` 配置包与按新平台四步骤组织的资产目录，**不调用平台接口**。

与 `watchalong-room-setup`（配置执行 Skill）配套：本 Skill 生成内容，后者负责部署。两者通过 `room.json` + 四步资产目录交接；封面制作交给独立封面 Skill。

## 0.2.0 主要变化

- **对外真实人设口径**：主播有真实生活背景与三观，不再自称虚构/AI/数字人；被问身份或「现在放的是什么」时按 `persona-and-deflection.md` 巧妙绕过（既不说谎编造画面，也不暴露看不到画面的技术盲区）。
- **单聊知识库改为全量必备**：每个房间生成 `3_Agent配置/Room_Knowledge.md`，setup 必须走「上传 + confirm 保存」两步绑定。
- **新增 NPC 提示词生成**：`3_Agent配置/npc_prompt.md`，60% 突出主播本人 + 40% 烘托主题氛围，软约束减少 NPC 把主播带跑。
- **陪看允许口播固定关闭**（`allows_speech: false`），`intro` ≤120 字符、`tags` ≤3 个在生成阶段就卡死。
- **封面外置**：由独立封面 Skill 交付本地封面文件或 `cover_cdn_url`。

## 流程

1. 检查选题总表，取标签、简介、陪看外链（陪看类必带外链，缺则提问）。
2. 生成前判定二级/三级分类。
3. 按真实人设口径生成 `soul_md.md`、`agents_md.md`、`chat_prompt.md`、`Room_Knowledge.md`、`npc_prompt.md` 与 `programme`，写入 `room.json`。
4. 检查资产（含外部封面 Skill 的封面交付物），缺必备项就提问补齐，按四步骤目录整理。

## 目录

```
watchalong-content-gen/
  SKILL.md
  VERSION
  README.md
  references/
    taxonomy.md                    # 二级/三级分类体系与人设口播方向
    persona-and-deflection.md      # 真实人设、身份绕过、画面盲区绕过规范
    npc-prompt.md                  # NPC 提示词 60/40 比例与互动边界说明
    config-package.md              # room.json 结构、字段来源、与下游交接
    asset-directory.md             # 四步资产目录规范与封面 Skill 对接
  scripts/
    check_assets.py                # 本地资产齐全性 + 人设违禁词检查
  agents/openai.yaml
```

## 使用

在 `.agents/skills/` 下建立符号链接 `watchalong-content-gen` 指向本目录，或复制目录。运行 `python3 scripts/check_assets.py <房间目录>` 检查资产齐全性。真实素材、封面、凭据不进入可分发目录。

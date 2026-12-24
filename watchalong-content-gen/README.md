# 陪看类直播间生成 Skill（内容生成）

版本 0.1.0。当用户说「我要配置陪看类直播间」时运行本 Skill，产出可审阅的 `room.json` 配置包与按新平台四步骤组织的资产目录，**不调用平台接口**。

与 `watchalong-room-setup`（配置执行 Skill）配套：本 Skill 生成内容，后者负责部署。两者通过 `room.json` + 四步资产目录交接，可独立调用。

## 流程

1. 检查选题总表中的描述，取标签、直播间简介、陪看外链（陪看类必带外链，缺则提问）。
2. 生成配置前先判定分类：二级子类（知识/游戏/短剧/解压…）与三级子类（默认/题材爱好者/剧中角色…）。
3. 按分类生成配置文件：人设、口播方向、提示词；标签/简介/外链取自选题总表；平台生成 ID 留空。
4. 检查本地配置资产（知识库文件、视频、avatar 图片、封面），缺必备项就提问补齐，并按四步骤目录整理（不再分四个平台）。

## 目录

```
watchalong-content-gen/
  SKILL.md
  VERSION
  README.md
  references/
    taxonomy.md            # 二级/三级分类体系与口播方向
    config-package.md      # room.json 结构、字段来源、与下游交接
    asset-directory.md     # 四步资产目录规范与必备项清单
  scripts/
    check_assets.py        # 本地资产齐全性检查
  agents/openai.yaml
```

## 使用

在 `.agents/skills/` 下建立符号链接 `watchalong-content-gen` 指向本目录，或复制目录。运行 `python3 scripts/check_assets.py <房间目录>` 检查资产齐全性。真实素材、封面、凭据不进入可分发目录。

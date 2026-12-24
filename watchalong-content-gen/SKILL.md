---
name: watchalong-content-gen
description: Generate the content package (room.json plus a four-step asset directory) for a watch-along (陪看) digital-human livestream from the topic sheet. Use when the user says they want to configure a watch-along room, or wants to prepare its profile, copy, tags, intro, external link, and asset checklist before deployment. Does not call the platform API.
---

# 陪看类直播间生成（内容生成）

当用户说「我要配置陪看类直播间」时，先运行本 Skill 生成可审阅的配置包与资产目录，再交由 `watchalong-room-setup` 执行部署。本 Skill **不调用任何平台接口**，只产成本机文件与提问；平台生成 ID 一律留空。

## 触发与边界

- 入口话术：「我要配置陪看类直播间」「生成陪看配置」等。
- 输入：选题总表、玩法、素材目录；可选的主播、语言、内容要求覆盖。
- 输出：`room.json` 配置包 + 按新平台四步骤组织的资产目录 + 缺项提问清单。
- 与下游交接见 [config-package.md](references/config-package.md)。

## 执行流程

按下面顺序串行执行；每步产出供下一步使用。

### 1. 检查选题总表中的描述

读取选题总表（飞书《直播间选题确认单》，以实时内容为准，不把本地快照当最新），逐行提取：

- 选题 / 主题描述、玩法、素材目录
- **标签、直播间简介、陪看外链**（YouTube、短剧链接等）——陪看类**必带外链**，从总表取；若总表缺外链，向用户提问补齐
- 可选的覆盖项：主播名、语言、音色倾向、栏目

选题总表的入口与字段口径见项目记忆库「直播间配置总表入口」；这是内容来源的默认约定。

### 2. 先判定分类层级（生成配置前）

在生成配置文件之前先定分类，二级、三级分开判定，口径见 [taxonomy.md](references/taxonomy.md)：

- **二级子类**：知识 / 游戏 / 短剧 / 解压 …（包括但不限于，以总表描述判定）
- **三级子类**：默认 / 题材爱好者 / 剧中角色 …（短剧等子类下再细分；三级决定口播身份与人设语气）

分类结果决定 `soul_md` / `agents_md` / 知识库文档的 Host identity 写法，以及平台运营分类编码。

### 3. 按分类生成配置文件

按子类模板生成内容，写入 `room.json`：

- 人设、口播方向、提示词（`soul_md` / `agents_md` 草稿、单聊提示词）
- 直播间名称（默认取原视频标题）、**标签、直播间简介、陪看外链**取自选题总表；陪看类必须有外链，缺则提问
- 平台生成 ID 字段留空（房 ID、形象 ID、音色 ID、Agent ID 等由下游实时解析）

注意：直播间简介是**数字人简介**（针对数字人、有个性），不是选题简介；若总表提供的是选题简介，按人设改写后交用户确认。

### 4. 检查本地配置资产，缺必备项就提问

检查本地文件夹中的配置资产是否齐全：知识库文件、视频（数字人底板 + 陪看背景视频）、avatar 图片、封面。资产清单与四步目录规范见 [asset-directory.md](references/asset-directory.md)。

- 必备项缺失 → 明确列出缺哪几项、放在哪个步骤目录，向用户提问补齐；补齐后复检。
- 齐全 → 按新平台四步骤整理目录（**不再分四个平台**），每个资产标注归属哪一步。

目录结构（新平台四步骤）：

```
MMDD_陪看_主播名/
  room.json                 # 配置包（内容意图 + 资产路径引用）
  1_数字人信息/              # 数字人视频底板、avatar 图片、头像
  2_直播间参数/              # 竖屏封面、画中画背景视频
  3_Agent配置/              # soul_md / agents_md / 知识库文件
  4_运营配置与建房/          # 主播头像、简介/标签/外链（在 room.json 中）
```

## 完成度与交接

输出后向用户报告：分类结果（二级/三级）、生成的配置包路径、四步资产目录、缺失项提问。用户审核通过后，调用 `watchalong-room-setup` 部署；本 Skill 不写平台、不填真实 ID、不保存登录凭据。

## 目录与文件

- `references/taxonomy.md` — 二级/三级分类体系与口播方向
- `references/config-package.md` — room.json 结构、字段来源、与下游交接
- `references/asset-directory.md` — 四步资产目录规范与必备项清单
- `scripts/check_assets.py` — 本地资产齐全性检查

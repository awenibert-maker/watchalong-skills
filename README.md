# 陪看类直播间 Skill（生成 + 配置）

两个可独立调用的 Skill，通过 `room.json` 配置包与按新平台四步骤组织的资产目录交接：

| Skill | 职责 | 是否调用平台 |
|---|---|---|
| `watchalong-content-gen` | 从选题总表取数、定二级/三级分类、生成配置包与四步资产目录、检查资产并提问缺项 | 否 |
| `watchalong-room-setup` | 校验资产与分类、提问正式/测试环境、按四步执行部署、遇错先报流程继续、回读验收 | 是 |

运行逻辑见 [陪看类直播间_Skill运行逻辑.mmd](陪看类直播间_Skill运行逻辑.mmd)。

## 共同口径

- 新配置房间**按新平台四步骤组织资产**（数字人信息 / 直播间参数 / Agent 配置 / 运营配置与建房），不再分旧四平台目录。
- 标签、直播间简介、陪看外链从选题总表读取；陪看类必带外链。
- 分类在生成配置前判定：二级（知识/游戏/短剧/解压…）+ 三级（默认/题材爱好者/剧中角色…）。
- 检索/记忆新后台内置默认开启；`audienceAvailable` 是只读运行状态、非配置项。
- 真实账号、Cookie、Token、房间 ID 不进入本仓库。

## 与旧 Skill 的关系

- `watchalong-live-config`：旧四平台流程（FaceMarket / FastDH / Manager / VivaLive 分开配置），历史环境过渡用。
- `watchalong-live-config-refactor`：重构平台单房间配置实测版；本仓库的 `watchalong-room-setup` 复用了它的四步流程、接口清单与 Ego 操作参考。

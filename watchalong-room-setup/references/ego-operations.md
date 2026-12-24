# Ego Lite 操作要点（新统一后台）

新后台没有可用的独立 API 登录流程时，用 Ego Lite 打开已登录的运营后台，在页面内用同源 `fetch` 调用业务接口。本页只记录本次实测有效的做法与坑。

## 启动

```bash
export PATH="$HOME/.local/bin:$PATH"
ego-browser skill
```

先读 `ego-browser skill` 的完整输出，再按当前版本用法执行 `ego-browser nodejs`。普通沙箱若无法连接 Ego，按宿主规则提升权限执行。用独立任务空间，例如：

```js
const task = await useTaskSpace("重构测试环境陪看配置")
const p = await task.page("p1")
await p.goto("https://www.vivalive.ai/vivalive-management/#/room-configuration")
```

## 页面内调用接口

在 `p.evaluate()` 里用同源 `fetch`，自动带登录 Cookie：

```js
const r = await p.evaluate(async () => {
  const res = await fetch("/viva-live-business-admin/live-room/v1/config/detail", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    body: JSON.stringify({ roomId: "..." })
  })
  return await res.json()
})
```

- 判断 `r.code === "10000"`（字符串或数字比较统一转字符串），再取 `r.data`。
- 上传：图片类用 `FormData`（`file/kind/roomId?/orientation?`）；`BACKGROUND_VIDEO`/`SINGING_VIDEO`/`AVATAR_VIDEO` 用原始 Blob 作 Body，类型放查询参数。
- 需要本地文件时用 `page.setInputFiles()` 或 Ego 文件选择 API，路径用当前机器绝对路径。

## 常见坑与恢复

- 点击“复制”等按钮后 `page.evaluate` 可能超时（渲染器挂起）；用 `task.newPage()` 开新页面，或重新 `goto` 列表页恢复。
- `task.pages()` 可能报 `TypeError: pages.map is not a function`；改用 `task.page("p1")` 直接取页面。
- 列表页 ID 被省略号截断；读取 `span.ant-typography-ellipsis` 的 `aria-label` 取完整值，或打开“查看/编辑”详情读取。
- 语义定位按钮可用：`p.click('loc=role:button[name="创建直播间"]')`；部分按钮用 `p.evaluate` 内 `element.click()` 触发。
- 登录态失效或需要人工登录时，按 Ego 指南移交任务空间，用户确认后继续。
- 任务完成后按 Skill 关闭任务空间：`task.finish({ keep: [] })`，不关闭用户自己的页面。

## 页面流程与接口的对应

页面四步对应接口：数字人信息（`avatar/create`、`task/detail`、`avatar/step/save`）→ 直播间参数（`material/upload`、`chat/update`、`room-config/save`）→ Agent 配置（`agent/create` 或 `agent/update`）→ 运营配置与建房（`public-assets/v1/upload`、`live-room/v1/create`）。页面操作与接口调用可以混用，但每步都以回读为准。

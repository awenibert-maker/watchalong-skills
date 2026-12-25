# Ego Lite 操作要点（新统一后台 · v0.2.0）

正常部署直接用 `python3 scripts/room_setup.py apply <房间目录> --env prod|test`，内部自动调用 Ego 完成全流程。本文件解释底层做法与手动排障时的注意事项。

## 启动与 CLI 调用方式

```bash
export PATH="$HOME/.local/bin:$PATH"
ego-browser skill   # 每次网页任务前先看当前版本用法
```

`ego-browser nodejs` **不支持把 `.js` 文件路径作为位置参数传入**。支持的三种方式：
1. stdin 管道：`ego-browser nodejs < script.js`（`room_setup.py` 用的就是这种：读取 `ego_runner.js` 源码写入子进程 stdin，后台线程写避免管道缓冲死锁，主线程流式读 stdout）。
2. `ego-browser nodejs -e "<script>"`。
3. 交互式。

普通沙箱若无法连接 Ego，按项目规则以提升权限（`require_escalated`）运行。`room_setup.py` 会自动设置环境变量：
- `ROOM_DIR`：业务房间目录绝对路径
- `TARGET_ENV`：`prod` 或 `test`
- `TASK_SPACE`（可选）：指定任务空间名（默认 `陪看部署-prod-<host>`，复用同名空间）
- `KEEP_SPACE=1`（可选）：跑完保留任务空间便于人工核对；默认结束自动关闭

## 页面与请求封装

```js
const spaceName = ...;
const spaces = await listTaskSpaces();
const task = spaces.some(s => s.name === spaceName)
  ? await useTaskSpace(spaceName)
  : await createTaskSpace(spaceName);
const p = task.page("p1");
await p.goto("https://www.vivalive.ai/vivalive-management/#/room-configuration", { timeout: 60000 });
```

- 普通 JSON 接口用 `p.fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(...), timeout: 60000})`。
  - 注意 **`p.fetch` 的 `body` 只接受字符串**，不能传 Buffer / ArrayBuffer / File（会报 `TypeError: page.fetch body must be string`）。
  - 返回的 `r.body` 通常是字符串，需 `JSON.parse`；业务码统一 `String(j.code) === "10000"`。

## 大文件上传的正确姿势（关键经验）

直接 `p.evaluate(async () => await fetch(...).then(r => r.json()))` 有两个大坑：
1. **`p.evaluate` 有内部超时（约 15 秒）且没有 `timeout` 参数可传**，上传 200MB 背景 TS 时会抛超时异常，但浏览器内的 fetch **可能仍在后台继续传或已经传完**，导致上层误以为失败而重复上传。
2. `p.fetch` 传不了二进制。

`ego_runner.js` 采用的**页面内后台 Promise 模式**（已验证稳定）：

1. `p.evaluate` 在 DOM 里注入隐藏的 `<input type="file" id="wl-setup-file-input">`。
2. 用 `await p.setInputFiles("#wl-setup-file-input", [绝对路径])` 把本地文件塞进 input（支持任意大小本地文件，不走 base64）。
3. 短 `p.evaluate` 启动**不 await 的异步任务**，把 Promise 结果挂到 `window.__wlJobs[key]`：
   ```js
   window.__wlJobs[key] = { done: false };
   (async () => {
     try {
       const f = inp.files[0];
       // 视频/知识库：body = f（原始字节），headers["Content-Type"] = "video/mp2t" 或 "application/octet-stream"
       // 图片：body = FormData（append kind/roomId/orientation/file）
       const res = await fetch(url, { method: "POST", headers, credentials: "include", body });
       const j = await res.json();
       window.__wlJobs[key] = { done: true, ok: res.ok && String(j.code) === "10000", status: res.status, json: j };
     } catch (e) {
       window.__wlJobs[key] = { done: true, ok: false, error: String(e && e.message || e) };
     }
   })();
   ```
4. 外层每 4 秒做一次短 `p.evaluate((k) => window.__wlJobs[k] || {done:false}, key)` 轮询（`evaluate` 传一个参数是支持的），最长可等 15 分钟，上传完成立即拿 `assetId`/`fileId` 并写入 `setup_state.json`。

## 常见坑与恢复

- **任务空间关闭**：必须 `await task.finish({ keep: [] })`。无参 `task.finish()` 或 `keep: false` 都会报错，`keep` 只接受 `"all"` 或字符串数组。`--keep-space` 时保留空间，之后可用 `useTaskSpace` 继续。
- **任务空间被回收**：隔太久或宿主重启后原 `useTaskSpace` 可能报 `Task space not found`；脚本按名字查 `listTaskSpaces()`，不存在则自动 `createTaskSpace`。如需人工登录，在新空间里打开后台让用户扫码/登录后再重跑 `apply`。
- **`evaluate` 点击后卡死 / 渲染器异常**：避免点「复制」按钮等触发剪贴板权限弹窗的控件；优先走接口。页面异常时可 `task.newPage()` 或重新 `goto`。
- **`task.pages()` 报 `pages.map is not a function`**：用 `task.page("p1")`。
- **内存与并发**：本机内存较小（如 8GB）时同时开多个浏览器/多个 Ego 任务空间容易导致浏览器进程被杀、上传中断。同一时间只跑一个部署任务空间，且不要多个会话并发写同一草稿（会互相顶 `updateTime` 造成 `40908/40920`）。
- **页面列表 ID 省略号截断**：不要用 DOM 文本猜完整 ID，统一调 `live-room/v1/list` 或 `detail` 接口获取。

## 运行节奏与幂等检查清单

- 上传后先落盘 `setup_state.json` 再进下一步；新建形象拿到 `requestId` 立即落盘再轮询。
- 下一步写操作前重新 `getCfg` 取最新 `updateTime`。
- 遇到 `40931`/`SYNCING` 果断换新草稿，不在锁死草稿上反复烧时间。
- 结束时务必打印一行 `SETUP_SUMMARY_JSON <json>`（`room_setup.py` 会解析它并保存到 `4_运营配置与建房/部署结果汇总.json`）。

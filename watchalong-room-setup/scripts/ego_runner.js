// Runs inside `ego-browser nodejs`. Reads plan/state from ROOM_DIR on disk.
// Env: ROOM_DIR (required), TARGET_ENV ("prod"|"test", default prod),
//      TASK_SPACE (optional), KEEP_SPACE ("1" to keep task space open).
const fs = await import("node:fs");
const path = await import("node:path");
const crypto = await import("node:crypto");

const ROOM_DIR = process.env.ROOM_DIR;
if (!ROOM_DIR) throw new Error("ROOM_DIR env is required");
const TARGET_ENV = process.env.TARGET_ENV === "test" ? "test" : "prod";
const ORIGIN = TARGET_ENV === "test" ? "https://www-test.vivalive.ai" : "https://www.vivalive.ai";
const BASE = "/viva-live-business-admin";
const KEEP_SPACE = process.env.KEEP_SPACE === "1";

const plan = JSON.parse(fs.readFileSync(path.join(ROOM_DIR, "setup_plan.json"), "utf8"));
const statePath = path.join(ROOM_DIR, "setup_state.json");
const state = fs.existsSync(statePath)
  ? JSON.parse(fs.readFileSync(statePath, "utf8"))
  : { version: 2, completed: [], uploads: {}, draftAssets: {}, kbUploads: {}, publicUploads: {}, problems: [] };

function saveState() {
  const tmp = statePath + ".tmp";
  fs.writeFileSync(tmp, JSON.stringify(state, null, 2));
  fs.renameSync(tmp, statePath);
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function reqId(scope, draftKey = "default") {
  const h = crypto.createHash("sha256").update(`wl-setup-v2:${draftKey}:${scope}`).digest("hex");
  const variant = ((parseInt(h[16], 16) & 0x3) | 0x8).toString(16);
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-4${h.slice(13, 16)}-${variant}${h.slice(17, 20)}-${h.slice(20, 32)}`;
}
function log(msg) { console.log(`[setup] ${msg}`); }
function extractRoomId(d) {
  if (!d) return null;
  if (typeof d === "string") return d;
  return d.roomId || d.id || d.draftRoomId || (d.room && (d.room.roomId || d.room.id)) || null;
}
function extractUrl(d) {
  if (!d) return null;
  if (typeof d === "string") return d;
  return d.url || d.cdnUrl || (d.data && (d.data.url || d.data.cdnUrl)) || null;
}
function recordProblem(step, err) {
  const item = { step, code: err && err.code ? String(err.code) : null, message: String(err && err.message || err) };
  state.problems.push(item);
  saveState();
  console.log(`[setup][PROBLEM] step=${step} code=${item.code} ${item.message}`);
}

const spaceName = process.env.TASK_SPACE || `陪看部署-${TARGET_ENV}-${plan.host.replace(/\s+/g, "")}`.slice(0, 40);
let task = null;
const spaces = await listTaskSpaces();
if (spaces.some((s) => s.name === spaceName)) {
  task = await useTaskSpace(spaceName);
} else {
  task = await createTaskSpace(spaceName);
}
const p = task.page("p1");
await p.goto(`${ORIGIN}/vivalive-management/#/room-configuration`, { timeout: 60000 });

async function api(pathname, body = {}, query = null) {
  let url = BASE + pathname;
  if (query) {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v !== undefined && v !== null && v !== "") q.set(k, String(v));
    const qs = q.toString();
    if (qs) url += (url.includes("?") ? "&" : "?") + qs;
  }
  const r = await p.fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
    timeout: 60000,
  });
  let j = null;
  try { j = typeof r.body === "string" ? JSON.parse(r.body) : r.body; } catch (e) {}
  if (!j || String(j.code) !== "10000") {
    const err = new Error(`${pathname} -> code=${j && j.code} msg=${j && j.message || ("HTTP " + r.status)}`);
    err.code = j && j.code;
    throw err;
  }
  return j.data;
}

async function apiTry(pathname, body = {}, query = null) {
  try { return { ok: true, data: await api(pathname, body, query) }; }
  catch (e) { return { ok: false, code: e.code || null, error: e.message }; }
}

async function getCfg(roomId) { return api("/live-room/v1/config/detail", { roomId }); }

async function waitCfg(roomId, pred, timeoutMs, label) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    const c = await getCfg(roomId);
    if (pred(c)) return c;
    await sleep(3000);
  }
  throw new Error(`等待超时：${label}`);
}

// Background file upload inside page (avoids page.evaluate 15s limit & p.fetch string-only body).
let jobSeq = 0;
async function uploadFile(absPath, urlPath, mode = "blob", extraQuery = {}, formFields = {}, contentType = "application/octet-stream", timeoutMs = 15 * 60 * 1000) {
  const fullUrl = urlPath.startsWith("http") || urlPath.startsWith("/") ? urlPath : BASE + urlPath;
  const url = fullUrl.startsWith("/")
    ? fullUrl
    : fullUrl; // browser fetch handles both relative and absolute
  await p.evaluate(() => {
    let inp = document.querySelector("#wl-setup-file-input");
    if (!inp) {
      inp = document.createElement("input");
      inp.type = "file";
      inp.id = "wl-setup-file-input";
      inp.style.display = "none";
      document.body.appendChild(inp);
    }
  });
  await p.setInputFiles("#wl-setup-file-input", [absPath]);
  const key = "job_" + (++jobSeq) + "_" + Date.now();
  const startInfo = await p.evaluate((cfgObj) => {
    window.__wlJobs = window.__wlJobs || {};
    const inp = document.querySelector("#wl-setup-file-input");
    const f = inp && inp.files && inp.files[0];
    if (!f) {
      window.__wlJobs[cfgObj.key] = { done: true, ok: false, error: "file input is empty after setInputFiles" };
      return { ok: false };
    }
    window.__wlJobs[cfgObj.key] = { done: false };
    (async () => {
      try {
        let body;
        const headers = {};
        if (cfgObj.mode === "form") {
          body = new FormData();
          for (const [k, v] of Object.entries(cfgObj.formFields || {})) {
            if (v !== undefined && v !== null) body.append(k, String(v));
          }
          body.append("file", f);
        } else {
          body = f;
          headers["Content-Type"] = cfgObj.contentType || "application/octet-stream";
        }
        const res = await fetch(cfgObj.url, { method: "POST", headers, credentials: "include", body });
        const j = await res.json();
        window.__wlJobs[cfgObj.key] = { done: true, ok: res.ok && String(j.code) === "10000", status: res.status, json: j };
      } catch (e) {
        window.__wlJobs[cfgObj.key] = { done: true, ok: false, error: String((e && e.message) || e) };
      }
    })();
    return { size: f.size, name: f.name };
  }, { key, url, mode, formFields, contentType });
  if (startInfo && startInfo.ok === false) throw new Error(`上传启动失败（未取到文件）：${absPath}`);
  log(`uploading ${path.basename(absPath)} (${(startInfo.size / 1048576).toFixed(1)} MB) -> ${urlPath}`);
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    await sleep(4000);
    const st = await p.evaluate((k) => (window.__wlJobs && window.__wlJobs[k]) || { done: false }, key);
    if (st.done) {
      if (st.ok) return st.json.data;
      const code = st.json && st.json.code;
      const err = new Error(`上传失败 ${path.basename(absPath)}: code=${code} msg=${(st.json && st.json.message) || st.error || st.status}`);
      err.code = code;
      throw err;
    }
  }
  throw new Error(`上传超时未完成（后台可能仍在传，未重复重传）：${path.basename(absPath)}`);
}

async function uploadMaterial(absPath, kind, roomId, draftScoped = true) {
  state.draftAssets[roomId] = state.draftAssets[roomId] || {};
  const ck = crypto.createHash("sha256").update(fs.readFileSync(absPath)).digest("hex");
  if (state.draftAssets[roomId][ck]) return state.draftAssets[roomId][ck];
  const extName = path.extname(absPath).slice(1).toLowerCase();
  let data;
  if (kind === "AVATAR_VIDEO" || kind === "CHAT_VIDEO" || kind === "BACKGROUND_VIDEO") {
    const q = new URLSearchParams({ kind });
    if (roomId) q.set("roomId", roomId);
    q.set("extension", kind === "BACKGROUND_VIDEO" ? "ts" : "mp4");
    const ctype = kind === "BACKGROUND_VIDEO" ? "video/mp2t" : "video/mp4";
    data = await uploadFile(absPath, `${BASE}/live-room/v1/material/upload?${q.toString()}`, "blob", {}, {}, ctype);
  } else {
    const fields = { kind };
    if (roomId) fields.roomId = roomId;
    if (kind === "ROOM_COVER") fields.orientation = "PORTRAIT";
    data = await uploadFile(absPath, `${BASE}/live-room/v1/material/upload`, "form", {}, fields);
  }
  const assetId = data && (data.assetId || (data.material && data.material.assetId));
  if (!assetId) throw new Error(`${kind} 上传未返回 assetId: ${JSON.stringify(data).slice(0, 200)}`);
  state.draftAssets[roomId][ck] = assetId;
  saveState();
  return assetId;
}

async function uploadPublicImage(absPath) {
  state.publicUploads = state.publicUploads || {};
  const ck = crypto.createHash("sha256").update(fs.readFileSync(absPath)).digest("hex");
  if (state.publicUploads[ck]) return state.publicUploads[ck];
  const data = await uploadFile(absPath, `${BASE}/public-assets/v1/upload`, "form");
  const url = extractUrl(data);
  if (!url) throw new Error(`public-assets upload 未返回 URL: ${JSON.stringify(data).slice(0, 200)}`);
  state.publicUploads[ck] = url;
  saveState();
  return url;
}

// --- Catalogs & voice/model resolution ---
log("checking login & catalogs");
await api("/admin-auth/v1/me", {});
const cats = await api("/live-category/v1/list", {});
const catList = Array.isArray(cats) ? cats : (cats && cats.items) || [];
let category = plan.category;
if (catList.length && !catList.some((c) => c.category === category)) {
  log(`category ${category} not in catalog, falling back to first available`);
  category = (catList.find((c) => c.category === "learn-with-me") || catList[0]).category;
}
const ttsList = await api("/live-room/v1/tts/list", {});
const models = await api("/live-room/v1/model/list", {});
let chatModel = null;
if (plan.chat.modelId) chatModel = models.find((m) => m.modelId === plan.chat.modelId);
if (!chatModel) chatModel = models.find((m) => (m.name || "").toLowerCase() === plan.chat.modelName.toLowerCase())
  || models.find((m) => (m.name || "").toLowerCase().includes(plan.chat.modelName.toLowerCase())) || models[0];

let tts = null;
if (plan.voice.ttsUid) tts = ttsList.find((t) => t.ttsUid === plan.voice.ttsUid);
if (!tts) tts = ttsList.find((t) => /hithink/i.test(t.name || "") || /hithink/i.test(t.provider || "")) || ttsList[0];
const ttsVoices = await api("/live-room/v1/voice/list", { source: "TTS", ttsUid: tts.ttsUid });
let mainVoice = plan.voice.voiceId ? ttsVoices.find((v) => v.voiceId === plan.voice.voiceId) : null;
if (!mainVoice && plan.voice.name) {
  mainVoice = ttsVoices.find((v) => v.name === plan.voice.name)
    || ttsVoices.find((v) => (v.name || "").startsWith(plan.voice.name.split(" - ")[0]))
    || ttsVoices.find((v) => (v.name || "").toLowerCase().includes(plan.voice.name.split(" - ")[0].toLowerCase()));
}
if (!mainVoice) throw new Error(`找不到主音色：${plan.voice.name || plan.voice.voiceId}`);
let chatVoice = null;
if (plan.chat.voiceName || mainVoice) {
  const mvs = await apiTry("/live-room/v1/voice/list", { source: "MODEL", modelId: chatModel.modelId });
  if (mvs.ok && Array.isArray(mvs.data)) {
    const want = (plan.chat.voiceName || plan.voice.name || "").split(" - ")[0].trim();
    chatVoice = mvs.data.find((v) => plan.chat.voiceName && v.name === plan.chat.voiceName)
      || mvs.data.find((v) => want && (v.name || "").toLowerCase().startsWith(want.toLowerCase()))
      || mvs.data.find((v) => v.voiceId === mainVoice.voiceId) || null;
  }
}
log(`resolved voice=${mainVoice.name} (${mainVoice.voiceId}); chatModel=${chatModel.name} chatVoice=${chatVoice ? chatVoice.name : "inherit"}`);

// --- Step 1: avatar & clean draft ---
let avatarId = state.avatarId || null;
let draftId = null;
let existingRoomId = plan.existingRoomId || state.opsRoomId || null;

async function pollAvatarTask(did, taskRid) {
  const t0 = Date.now();
  while (Date.now() - t0 < 12 * 60 * 1000) {
    const t = await api("/live-room/v1/task/detail", { roomId: did, requestId: taskRid });
    const st = t && (t.status || t.taskStatus || t.state);
    if (st === "COMPLETED" || t.avatarId) {
      avatarId = t.avatarId || (await getCfg(did)).avatarId;
      return avatarId;
    }
    if (st === "FAILED" || st === "TIMEOUT") throw new Error(`avatar 创建任务失败：${st} ${JSON.stringify(t).slice(0, 200)}`);
    await sleep(5000);
  }
  throw new Error("avatar 创建任务轮询超时（可重跑 apply 继续轮询，不会重复提交）");
}

async function ensureFreshDraftWithAvatar(avId) {
  const seed = crypto.randomUUID();
  const d = await api("/live-room/v1/draft/create", { requestId: reqId("draft-create", seed) });
  let did = extractRoomId(d);
  if (!did) throw new Error("draft/create 未返回 roomId: " + JSON.stringify(d).slice(0, 300));
  let c = await getCfg(did);
  const sel = await apiTry("/live-room/v1/avatar/select", { roomId: did, expectedUpdateTime: c.updateTime, avatarId: avId });
  if (!sel.ok) throw new Error("avatar/select 失败：" + sel.error);
  c = await waitCfg(did, (x) => x.avatarId === avId, 45000, "avatar/select 生效");
  if (c.avatarId && c.avatarId !== avId) {
    log(`note: selected draft avatarId=${c.avatarId} differs from ${avId}`);
  }
  avatarId = c.avatarId || avId;
  draftId = did;
  state.draftRoomId = draftId;
  saveState();
  return draftId;
}

if (existingRoomId) {
  const r = await apiTry("/live-room/v1/detail", { roomId: existingRoomId });
  if (r.ok) {
    log(`resuming on existing room ${existingRoomId} (${r.data.name})`);
    draftId = existingRoomId;
    let c = await getCfg(draftId);
    avatarId = c.avatarId || avatarId;
  } else {
    log(`existingRoomId ${existingRoomId} not found, creating a new one`);
    existingRoomId = null;
  }
}

if (!existingRoomId) {
  // Prefer reusing an already-published avatarId via clean draft/create + avatar/select (avoids 3min avatar creation)
  const reuseAvId = avatarId || (state.reuseAvatarId || null);
  if (reuseAvId) {
    try {
      await ensureFreshDraftWithAvatar(reuseAvId);
      log(`reused avatar ${avatarId} on clean draft ${draftId}`);
    } catch (e) {
      log(`reuse avatar failed (${e.message}), will create fresh avatar`);
      avatarId = null;
    }
  }
  if (!draftId) {
    // Resume a previously started avatar creation if it was already submitted and never confirmed
    if (state.pendingAvatarCreate && state.pendingAvatarCreate.requestId && state.draftRoomId) {
      draftId = state.draftRoomId;
      log(`resuming pending avatar task ${state.pendingAvatarCreate.requestId} on draft ${draftId}`);
      await pollAvatarTask(draftId, state.pendingAvatarCreate.requestId);
    }
    if (!draftId || !avatarId) {
      const videoAssetId = await uploadMaterial(plan.files.avatar_video.path, "AVATAR_VIDEO", null);
      let coverAssetId;
      if (plan.files.avatar_cover) coverAssetId = await uploadMaterial(plan.files.avatar_cover.path, "AVATAR_COVER", null);
      const rid = reqId("avatar-create", `${plan.host}:${plan.files.avatar_video.sha256.slice(0, 16)}`);
      const body = {
        requestId: rid,
        purpose: "LIVE",
        live: {
          avatarName: plan.host,
          ...(plan.intro ? { profile: plan.intro } : {}),
          ...(coverAssetId ? { coverAssetId } : {}),
          abilities: { ttsUid: tts.ttsUid, advanceVoiceUid: mainVoice.voiceId },
          videos: [{ assetId: videoAssetId, name: plan.files.avatar_video.name, isDefault: true }],
        },
      };
      const d = await api("/live-room/v1/avatar/create", body);
      const reqRid = (d && d.requestId) || body.requestId;
      draftId = extractRoomId(d);
      if (!draftId) throw new Error("avatar/create 未返回草稿 roomId: " + JSON.stringify(d).slice(0, 300));
      state.draftRoomId = draftId;
      state.pendingAvatarCreate = { requestId: reqRid };
      saveState();
      await pollAvatarTask(draftId, reqRid);
    }
  }
  if (!avatarId) avatarId = (await getCfg(draftId)).avatarId;
  state.avatarId = avatarId;
  delete state.pendingAvatarCreate;
  saveState();
  log(`avatar ready ${avatarId} on draft ${draftId}`);

  // Ensure selection allowsSpeech=false and publish
  const res = await api("/live-room/v1/avatar/resources", { roomId: draftId });
  const videos = (res.videos || []).slice().sort((a, b) => Number(b.isDefault) - Number(a.isDefault));
  const defVideo = videos.find((v) => v.isDefault) || videos[0];
  if (!defVideo || !defVideo.resourceId) throw new Error("avatar/resources 无可用 resourceId");
  state.resourceId = defVideo.resourceId;
  let c = await getCfg(draftId);
  const stepSave = await apiTry("/live-room/v1/avatar/step/save", {
    roomId: draftId,
    expectedUpdateTime: c.updateTime,
    avatarId: avatarId || c.avatarId,
    publish: true,
    profile: {
      avatarName: plan.host,
      ...(plan.intro ? { description: plan.intro } : {}),
      abilities: { ttsUid: tts.ttsUid, advanceVoiceUid: mainVoice.voiceId },
      roomId: draftId,
      expectedUpdateTime: c.updateTime,
    },
    selection: {
      initialTemplateName: defVideo.resourceId,
      templates: videos.map((v) => ({ name: v.resourceId, document: plan.templateDoc, allowsSpeech: plan.forceAllowsSpeech ? !!plan.allowsSpeech : false })),
    },
  });
  if (!stepSave.ok) {
    log(`avatar/step/save warning: ${stepSave.error} (继续检查资源是否已可用)`);
    recordProblem("step1_publish", stepSave.error);
  }
  state.avatarId = avatarId || c.avatarId;
  state.draftRoomId = draftId;
  saveState();
}

// --- Step 2: roomConfig + chat + knowledge (two-step, mandatory) ---
async function runStep2(currentRoomId) {
  const isDraft = !existingRoomId;
  const a = state.draftAssets[currentRoomId] = state.draftAssets[currentRoomId] || {};
  let coverAssetId = null;
  if (plan.files.cover_jpg) {
    coverAssetId = await uploadMaterial(plan.files.cover_jpg.path, "ROOM_COVER", currentRoomId);
  } else if (plan.coverCdnUrl) {
    coverAssetId = plan.coverCdnUrl;
  }
  const bgAssetId = await uploadMaterial(plan.files.bg_ts.path, "BACKGROUND_VIDEO", currentRoomId);

  // Chat enable/update
  let c = await getCfg(currentRoomId);
  if (plan.chat.enabled) {
    let chatVideoAssetId;
    if (!c.chatAvatarId) {
      if (!plan.files.chat_video) throw new Error("新建单聊需要 CHAT_VIDEO（1v1.mp4），缺失会报 40943");
      chatVideoAssetId = await uploadMaterial(plan.files.chat_video.path, "CHAT_VIDEO", currentRoomId);
    }
    const chatBody = {
      roomId: currentRoomId,
      expectedUpdateTime: c.updateTime,
      enabled: true,
      requestId: reqId("chat-update", currentRoomId),
      ...(chatModel ? { modelId: chatModel.modelId } : {}),
      ...(chatVoice ? { voiceId: chatVoice.voiceId } : {}),
      behavior: {
        prompt: plan.chatPrompt,
        enableGreeting: !!plan.chat.greetingEnabled,
        ...(plan.chat.greeting ? { greeting: plan.chat.greeting } : {}),
      },
      ...(chatVideoAssetId ? { chatVideoAssetId } : {}),
    };
    c = await api("/live-room/v1/chat/update", chatBody);
    c = await waitCfg(currentRoomId, (x) => x.chatAvatarId && x.chatStatus === "COMPLETED", 6 * 60 * 1000, "单聊数字人 COMPLETED");
    state.chatAvatarId = c.chatAvatarId;
    saveState();

    // Knowledge base two-step: upload each file -> confirm (merging existing files!) -> readback
    const kbDetail0 = await api("/live-room/v1/chat/knowledge/detail", { roomId: currentRoomId, chatAvatarId: c.chatAvatarId });
    const existingIds = ((kbDetail0 && kbDetail0.files) || []).map((f) => f.fileId).filter(Boolean);
    state.kbUploads[currentRoomId] = state.kbUploads[currentRoomId] || {};
    const kbCache = state.kbUploads[currentRoomId];
    const ourFileIds = [];
    const ourNames = [];
    for (const kf of plan.kbFiles) {
      const kkey = kf.sha256;
      let fid = kbCache[kkey];
      if (!fid) {
        const q = new URLSearchParams({ roomId: currentRoomId, fileName: kf.name, chatAvatarId: c.chatAvatarId });
        const data = await uploadFile(kf.path, `${BASE}/live-room/v1/chat/knowledge/upload?${q.toString()}`, "blob", {}, {}, "application/octet-stream");
        fid = data && data.fileId;
        if (!fid) throw new Error("知识库 upload 未返回 fileId: " + JSON.stringify(data).slice(0, 200));
        kbCache[kkey] = fid;
        saveState();
      }
      ourFileIds.push(fid);
      ourNames.push(kf.name);
    }
    const fileIds = [...new Set([...ourFileIds, ...existingIds])];
    // confirm with retry on transient 50209 (reuse fileIds & pendingId; never re-upload)
    let confirmed = false;
    let lastKbErr = "";
    for (let attempt = 0; attempt < 5; attempt++) {
      const kd = await api("/live-room/v1/chat/knowledge/detail", { roomId: currentRoomId, chatAvatarId: c.chatAvatarId });
      const pendingId = (kd && kd.pendingId) || undefined;
      const r = await apiTry("/live-room/v1/chat/knowledge/confirm", { roomId: currentRoomId, chatAvatarId: c.chatAvatarId, fileIds, ...(pendingId ? { pendingId } : {}) });
      if (r.ok) { confirmed = true; break; }
      lastKbErr = r.error;
      log(`knowledge confirm attempt ${attempt + 1} failed (${r.code}): ${r.error}`);
      if (String(r.code) !== "50209" && String(r.code) !== "network") break;
      await sleep(8000);
    }
    if (!confirmed) throw new Error("知识库 confirm 失败：" + lastKbErr);
    // Poll detail to confirm binding visible
    await sleep(3000);
    const kdAfter = await api("/live-room/v1/chat/knowledge/detail", { roomId: currentRoomId, chatAvatarId: c.chatAvatarId });
    const gotIds = new Set(((kdAfter && kdAfter.files) || []).map((f) => f.fileId));
    const gotNames = new Set(((kdAfter && kdAfter.files) || []).map((f) => f.fileName));
    const allBound = ourFileIds.every((id) => gotIds.has(id)) || ourNames.every((n) => gotNames.has(n));
    if (!allBound) throw new Error("知识库 confirm 后回读未看到绑定文件：" + JSON.stringify(kdAfter).slice(0, 300));
    state.kbBound = { fileIds: [...gotIds], pendingId: kdAfter.pendingId || null };
    saveState();
    log(`knowledge base confirmed: ${gotIds.size} file(s), pendingId=${kdAfter.pendingId || null}`);
  }

  // roomConfig save
  c = await getCfg(currentRoomId);
  const rcEndpoint = c.vivaliveRoomId ? "/live-room/v1/manager-room/update" : "/live-room/v1/room-config/save";
  const baseRc = c.roomConfig || {};
  const rc = {
    ...baseRc,
    roomType: baseRc.roomType || "LOCAL",
    hostName: plan.host,
    name: plan.title,
    covers: coverAssetId ? [{ assetId: coverAssetId, orientation: "PORTRAIT" }] : (baseRc.covers || []),
    backgroundAssetIds: [bgAssetId],
    backgroundVideoResolution: plan.bgResolution || "1080x1920",
    singingAssetId: baseRc.singingAssetId || null,
  };
  const saveRes = await apiTry(rcEndpoint, { roomId: currentRoomId, expectedUpdateTime: c.updateTime, requestId: reqId("room-config", currentRoomId), roomConfig: rc });
  if (!saveRes.ok) {
    recordProblem("step2_room_config", saveRes.error);
    log("room-config save 报错已记录，继续后续步骤（运营 cover/背景另行生效）");
  }
}

try {
  await runStep2(draftId);
} catch (e) {
  recordProblem("step2", e);
}

// --- Step 3: Agent (allows_speech=false, npc_config enabled with prompt) ---
async function runStep3(currentRoomId) {
  const res = await api("/live-room/v1/avatar/resources", { roomId: currentRoomId });
  const videos = (res.videos || []).slice().sort((a, b) => Number(b.isDefault) - Number(a.isDefault));
  const defVideo = videos.find((v) => v.isDefault) || videos[0];
  if (!defVideo) throw new Error("avatar/resources 为空，无法生成模板");
  const allows = plan.forceAllowsSpeech ? !!plan.allowsSpeech : false;
  const body = {
    agent_md: plan.agentsMd,
    soul_md: plan.soulMd,
    programme: plan.programme,
    interactions: plan.interactions || [],
    templates: videos.map((v) => ({ name: v.resourceId, document: plan.templateDoc, allows_speech: allows })),
    speech_language: plan.speechLanguage,
    speech_emotion_enabled: plan.speechEmotionEnabled !== false,
    initial_template_name: defVideo.resourceId,
    npc_config: { enabled: plan.npcEnabled, prompt: plan.npcEnabled ? plan.npcPrompt : (plan.npcPrompt || "") },
  };
  const ad = await apiTry("/live-room/v1/agent/detail", { roomId: currentRoomId });
  const hasScenario = ad.ok && ad.data && (ad.data.agentScenarioId || (ad.data.scenario && ad.data.scenario.config && ad.data.scenario.config.templates));
  const c = await getCfg(currentRoomId);
  const ep = hasScenario ? "/live-room/v1/agent/update" : "/live-room/v1/agent/create";
  await api(ep, body, { roomId: currentRoomId, expectedUpdateTime: c.updateTime });
  const verify = await api("/live-room/v1/agent/detail", { roomId: currentRoomId });
  state.agentId = (verify && (verify.agentScenarioId || verify.scenarioId)) || null;
  saveState();
  log(`agent saved via ${ep}, scenarioId=${state.agentId}`);
}

try {
  await runStep3(draftId);
} catch (e) {
  recordProblem("step3_agent", e);
}

// --- Step 4: Ops room create / update ---
async function buildOpsBody(currentRoomId, isCreate) {
  const hostAvatarUrl = await uploadPublicImage(plan.files.host_avatar.path);
  let coverUrl = plan.coverCdnUrl;
  if (!coverUrl && plan.files.cover_raw) coverUrl = await uploadPublicImage(plan.files.cover_raw.path);
  let userId = state.userId || plan.userId || null;
  if (!userId && !isCreate) {
    const od = await apiTry("/live-room/v1/detail", { roomId: currentRoomId });
    if (od.ok) userId = od.data.userId;
  }
  if (!userId) {
    userId = crypto.randomBytes(8).toString("hex");
    // ensure not colliding with existing room userIds
    const list = await apiTry("/live-room/v1/list", { pageNo: 1, pageSize: 100 });
    const used = new Set(((list.data && list.data.items) || []).map((x) => x.userId));
    while (used.has(userId)) userId = crypto.randomBytes(8).toString("hex");
  }
  state.userId = userId;
  saveState();
  const body = {
    userId,
    name: plan.title,
    cover: coverUrl,
    userName: plan.host,
    userAvatarUrl: hostAvatarUrl,
    category,
    featured: false,
    sortNum: plan.sortNum,
    enabled: plan.enabled,
    broadcastMode: plan.broadcastMode || "CLICK",
    songRequest: { enabled: false, queueTheme: "DEFAULT" },
    intro: plan.intro,
    introLinks: [],
    quickComments: [],
    tags: plan.tags,
    socialLinks: plan.socialLinks || [],
    avatarId: avatarId || undefined,
  };
  if (isCreate) {
    const c = await getCfg(currentRoomId);
    body.draftRoomId = currentRoomId;
    body.expectedUpdateTime = c.updateTime;
    body.requestId = reqId("ops-create", currentRoomId);
  } else {
    const c = await getCfg(currentRoomId);
    body.roomId = currentRoomId;
    body.expectedUpdateTime = c.updateTime;
    body.vivaliveRoomId = c.vivaliveRoomId || "";
    // Frontend does NOT send requestId on live-room/v1/update (only on create).
    delete body.requestId;
  }
  return body;
}

// Check draft status helper: avoid writing create into a SYNCING draft
async function isDraftStuck(did) {
  const r = await apiTry("/live-room/v1/config/detail", { roomId: did });
  if (!r.ok) return true;
  return r.data.configStatus === "SYNCING" || !!r.data.pendingOperation;
}

async function opsStep() {
  if (existingRoomId) {
    const body = await buildOpsBody(existingRoomId, false);
    // For update, strip draftRoomId fields already handled; run with retry on 40908 by refetching UT once
    let r = await apiTry("/live-room/v1/update", body);
    if (!r.ok && String(r.code) === "40908") {
      await sleep(2000);
      const body2 = await buildOpsBody(existingRoomId, false);
      r = await apiTry("/live-room/v1/update", body2);
    }
    if (!r.ok) throw new Error("运营 update 失败：" + r.error);
    const d = await api("/live-room/v1/detail", { roomId: existingRoomId });
    if (d.enabled !== plan.enabled) {
      await api(plan.enabled ? "/live-room/v1/publish" : "/live-room/v1/unpublish", { roomId: existingRoomId });
    }
    state.opsRoomId = existingRoomId;
    state.vivaliveRoomId = d.vivaliveRoomId || null;
    saveState();
    return existingRoomId;
  }

  // Create new ops room. Handle 40931 SYNCING by moving to a fresh draft ONCE (no infinite loops).
  let createResult = null;
  for (let attempt = 0; attempt < 2; attempt++) {
    if (await isDraftStuck(draftId)) {
      throw new Error(`草稿 ${draftId} 处于 SYNCING/pendingOperation，跳过写入新建；将尝试换新草稿`);
    }
    const body = await buildOpsBody(draftId, true);
    const r = await apiTry("/live-room/v1/create", body);
    if (r.ok) {
      createResult = r.data;
      break;
    }
    recordProblem("step4_create_attempt" + (attempt + 1), r.error);
    // Check whether it actually landed despite error/timeout
    const dNow = await getCfg(draftId);
    if (dNow.vivaliveRoomId) {
      createResult = { roomId: dNow.roomId };
      break;
    }
    const list = await apiTry("/live-room/v1/list", { pageNo: 1, pageSize: 20 });
    const match = ((list.data && list.data.items) || []).find((x) => x.name === plan.title && x.userId === state.userId);
    if (match) {
      createResult = { roomId: match.roomId };
      break;
    }
    const code = String(r.code);
    if ((code === "40931" || code === "40908" || code === "50201") && attempt === 0) {
      log(`create returned ${code}; recovering with a fresh draft reusing avatar ${avatarId}`);
      // Same-draft SYNCING state means draft is unusable; move to fresh draft via avatar/select and redo step2+3 there
      await ensureFreshDraftWithAvatar(avatarId);
      await runStep2(draftId);
      await runStep3(draftId);
      continue;
    }
    throw new Error("运营建房 create 失败：" + r.error);
  }
  let opsRoomId = extractRoomId(createResult);
  if (!opsRoomId) {
    // Create succeeded but returned detail object or id elsewhere: fetch from cfg/list
    const dNow = await getCfg(draftId);
    if (dNow.roomId && (await apiTry("/live-room/v1/detail", { roomId: dNow.roomId })).ok) opsRoomId = dNow.roomId;
    if (!opsRoomId) {
      const list = await api("/live-room/v1/list", { pageNo: 1, pageSize: 20 });
      const match = (list.items || []).find((x) => x.name === plan.title && x.userId === state.userId);
      if (match) opsRoomId = match.roomId;
    }
  }
  if (!opsRoomId) throw new Error("建房后未能确认运营 roomId");
  state.opsRoomId = opsRoomId;
  saveState();
  // Ensure enabled state matches plan (create may honor enabled directly; verify)
  let d = await api("/live-room/v1/detail", { roomId: opsRoomId });
  if (d.enabled !== plan.enabled) {
    await api(plan.enabled ? "/live-room/v1/publish" : "/live-room/v1/unpublish", { roomId: opsRoomId });
    d = await api("/live-room/v1/detail", { roomId: opsRoomId });
  }
  state.vivaliveRoomId = d.vivaliveRoomId || null;
  saveState();
  return opsRoomId;
}

let finalRoomId = null;
try {
  finalRoomId = await opsStep();
} catch (e) {
  recordProblem("step4_ops", e);
}

// --- Final verification & snapshot ---
const summary = { roomDir: ROOM_DIR, targetEnv: TARGET_ENV, problems: state.problems, opsRoomId: state.opsRoomId || null, vivaliveRoomId: state.vivaliveRoomId || null };
try {
  const targetId = finalRoomId || state.opsRoomId || draftId;
  const c = await getCfg(targetId);
  const ad = await apiTry("/live-room/v1/agent/detail", { roomId: targetId });
  const od = await apiTry("/live-room/v1/detail", { roomId: targetId });
  const kb = c.chatAvatarId ? await apiTry("/live-room/v1/chat/knowledge/detail", { roomId: targetId, chatAvatarId: c.chatAvatarId }) : { ok: false };
  summary.configStatus = c.configStatus;
  summary.chatStatus = c.chatStatus;
  summary.chatAvatarId = c.chatAvatarId || null;
  summary.avatarId = c.avatarId || null;
  summary.knowledge = kb.ok ? { files: (kb.data.files || []).map((f) => ({ fileId: f.fileId, fileName: f.fileName })), pendingId: kb.data.pendingId } : kb;
  summary.agent = ad.ok && ad.data.scenario && ad.data.scenario.config
    ? { templates: ad.data.scenario.config.templates, npcConfig: ad.data.scenario.config.npcConfig, speechLanguage: ad.data.scenario.config.speechLanguage }
    : ad;
  summary.ops = od.ok
    ? { name: od.data.name, enabled: od.data.enabled, liveState: od.data.liveState, cover: od.data.cover, tags: od.data.tags, intro: od.data.intro, vivaliveRoomId: od.data.vivaliveRoomId }
    : od;

  // Update room.json platform_ids (non-destructive)
  const roomJsonPath = path.join(ROOM_DIR, "room.json");
  const roomJson = JSON.parse(fs.readFileSync(roomJsonPath, "utf8"));
  roomJson.platform_ids = roomJson.platform_ids || {};
  Object.assign(roomJson.platform_ids, {
    draftRoomId: draftId,
    roomId: summary.opsRoomId,
    vivaliveRoomId: summary.vivaliveRoomId,
    avatarId: summary.avatarId || avatarId,
    chatAvatarId: summary.chatAvatarId,
    agentId: state.agentId || roomJson.platform_ids.agentId,
    chatModelId: chatModel && chatModel.modelId,
    chatVoiceId: chatVoice ? chatVoice.voiceId : (c.chatVoiceId || null),
    voiceId: mainVoice.voiceId,
    userId: state.userId || null,
  });
  roomJson.deployment = roomJson.deployment || {};
  roomJson.deployment.enabled = summary.ops ? summary.ops.enabled : plan.enabled;
  saveJsonAtomicNode(roomJsonPath, roomJson);

  // Update knowledge_file field to primary kb path for downstream visibility
  const outDir = path.join(ROOM_DIR, "4_运营配置与建房");
  fs.mkdirSync(outDir, { recursive: true });
  saveJsonAtomicNode(path.join(outDir, "当前后台状态.json"), { ...c, agent: ad.data || null, ops: od.data || null, knowledge: summary.knowledge });
} catch (e) {
  recordProblem("verify", e);
  summary.verifyError = e.message;
}

function saveJsonAtomicNode(p, obj) {
  const tmp = p + ".tmp";
  fs.writeFileSync(tmp, JSON.stringify(obj, null, 2));
  fs.renameSync(tmp, p);
}

saveState();
console.log("SETUP_SUMMARY_JSON " + JSON.stringify(summary));

if (!KEEP_SPACE) {
  try { await task.finish({ keep: [] }); } catch (e) { console.log("finish warn:", e.message); }
}

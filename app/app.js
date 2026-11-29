/* 쇼츠 스튜디오 앱
 * - 입력 화면은 이 앱, 제작 서버는 내 GitHub 저장소의 Actions(.github/workflows/mobile-shorts.yml)
 * - 만들기 = '쇼츠 만들기' 양식과 같은 형식의 이슈 열기, 허락/고치기 = 그 이슈에 댓글
 * - 서버가 단 댓글의 숨은 표시(<!-- shorts:종류 {...} -->)로 진행 상태를 읽는다
 * - GitHub 토큰은 이 기기 localStorage에만, API 키들은 저장소 Secrets에 암호화해서 넣는다
 */
(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => [...document.querySelectorAll(s)];
  const API = "https://api.github.com";
  const BOT = "github-actions[bot]";

  // ── 저장 (실패해도 앱은 동작) ─────────────────────────────────
  const store = {
    get(k) { try { return localStorage.getItem("ss." + k) || ""; } catch { return ""; } },
    set(k, v) { try { v ? localStorage.setItem("ss." + k, v) : localStorage.removeItem("ss." + k); } catch {} },
  };

  function defaultRepo() {
    const host = location.hostname;
    const seg = location.pathname.split("/").filter(Boolean)[0];
    if (host.endsWith(".github.io") && seg) return `${host.split(".")[0]}/${seg}`;
    return "jeyong0905-sudo/short-syudio";
  }

  store.set("token", ""); // 예전 버전의 평문 토큰은 지운다
  const S = {
    token: "", // 메모리에만. 기기에는 비밀번호로 암호화한 금고(vault)만 저장
    repo: store.get("repo") || defaultRepo(),
    login: store.get("login"),
    private: store.get("private") === "1",
    secrets: new Set(),
    shorts: [],
    current: null,
    poll: null,
  };

  // ── 토큰 금고: PBKDF2(60만 회) + AES-GCM, 비밀번호는 저장하지 않음 ──
  const enc = new TextEncoder(), dec = new TextDecoder();
  const b64 = (u8) => btoa(String.fromCharCode(...u8));
  const unb64 = (t) => Uint8Array.from(atob(t), (c) => c.charCodeAt(0));
  async function vaultKey(pin, salt) {
    const base = await crypto.subtle.importKey("raw", enc.encode(pin), "PBKDF2", false, ["deriveKey"]);
    return crypto.subtle.deriveKey({ name: "PBKDF2", salt, iterations: 600000, hash: "SHA-256" },
      base, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
  }
  async function sealToken(token, pin) {
    const salt = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
    const ct = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await vaultKey(pin, salt), enc.encode(token)));
    store.set("vault", JSON.stringify({ v: 1, salt: b64(salt), iv: b64(iv), ct: b64(ct) }));
    store.set("fails", "");
  }
  async function openVault(pin) {
    const v = JSON.parse(store.get("vault"));
    const pt = await crypto.subtle.decrypt({ name: "AES-GCM", iv: unb64(v.iv) }, await vaultKey(pin, unb64(v.salt)), unb64(v.ct));
    return dec.decode(pt);
  }
  const hasVault = () => !!store.get("vault");
  const MAX_FAILS = 5, LOCK_AFTER_MS = 5 * 60 * 1000;

  function lock() {
    S.token = ""; S.secrets = new Set(); stopPoll();
    $("#pin").value = ""; msg($("#pin-msg"), "");
    go("lock");
  }
  async function unlock() {
    const pin = $("#pin").value;
    if (!pin) return $("#pin").focus();
    $("#unlock").disabled = true;
    try {
      S.token = await openVault(pin);
      store.set("fails", "");
      $("#pin").value = "";
      go("home");
      loadSecrets().then(refreshPolishDefault);
    } catch {
      const fails = Number(store.get("fails") || 0) + 1;
      if (fails >= MAX_FAILS) { wipe(); msg($("#pin-msg"), "비밀번호를 5번 틀려서 토큰을 지웠어요. 설정에서 다시 연결해 주세요.", "err"); setTimeout(() => go("settings"), 1800); }
      else { store.set("fails", String(fails)); msg($("#pin-msg"), `비밀번호가 틀렸어요. (${MAX_FAILS - fails}번 남음)`, "err"); }
      $("#pin").value = "";
    } finally { $("#unlock").disabled = false; }
  }
  function wipe() {
    ["vault", "fails", "login", "private", "token"].forEach((k) => store.set(k, ""));
    Object.assign(S, { token: "", login: "", private: false, secrets: new Set() });
    setConn();
  }
  $("#unlock").addEventListener("click", unlock);
  $("#pin").addEventListener("keydown", (e) => { if (e.key === "Enter") unlock(); });
  $("#forgot").addEventListener("click", () => {
    if (!confirm("이 기기의 연결을 지우고 다시 연결할까요? (저장소의 키와 영상은 그대로예요)")) return;
    wipe(); go("settings");
  });
  // 자동 잠금: 5분 넘게 다른 앱에 있거나, 5분 동안 아무것도 안 하면
  let hiddenAt = 0, lastActive = Date.now();
  ["pointerdown", "keydown"].forEach((ev) => document.addEventListener(ev, () => (lastActive = Date.now()), { passive: true }));
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) hiddenAt = Date.now();
    else if (S.token && hiddenAt && Date.now() - hiddenAt > LOCK_AFTER_MS) lock();
  });
  setInterval(() => { if (S.token && Date.now() - lastActive > LOCK_AFTER_MS && !S.poll) lock(); }, 30000);

  // ── GitHub API ────────────────────────────────────────────────
  async function gh(path, { method = "GET", body, raw } = {}) {
    if (!S.token) throw new Error(hasVault() ? "잠겨 있어요. 비밀번호로 열어 주세요." : "설정에서 GitHub 토큰을 먼저 넣어 주세요.");
    const res = await fetch(API + path, {
      method,
      headers: {
        Authorization: "Bearer " + S.token,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        ...(body ? { "Content-Type": "application/json" } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
    if (res.status === 401) { if (hasVault()) setTimeout(() => toast("토큰이 만료됐거나 취소됐어요. 설정에서 새 토큰을 넣어 주세요.", 5000)); }
    if (raw) return res;
    if (res.status === 204) return null;
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const why = {
        401: "토큰이 맞지 않거나 만료됐어요. 설정에서 새 토큰을 넣어 주세요.",
        403: "토큰 권한이 부족해요. 설정의 '토큰 만드는 법'에 있는 권한을 모두 켜 주세요.",
        404: "저장소를 찾을 수 없어요. 저장소 이름과 토큰의 저장소 선택을 확인해 주세요.",
      }[res.status];
      throw new Error(why || data.message || `GitHub 오류 (${res.status})`);
    }
    return data;
  }
  const R = () => `/repos/${S.repo}`;

  // ── 이슈 형식 (studio/mobile.py와 같은 양식) ───────────────────
  function issueBody({ topic, story, length, polish, voice, tone, background }) {
    const f = (k, v) => `### ${k}\n\n${v || "_No response_"}\n`;
    return [f("주제", topic), f("이야기", story), f("길이", length),
      f("Claude가 다듬기", polish ? "예" : "아니요 (내 이야기 그대로)"), f("목소리", voice), f("분위기", tone), f("배경", background || "기본")].join("\n");
  }
  const isShorts = (i) => !i.pull_request && /### 주제/.test(i.body || "") && /### 이야기/.test(i.body || "");
  const topicOf = (i) => ((i.body || "").match(/### 주제\s+([^\n]+)/) || [])[1] || i.title.replace(/^🎬\s*/, "");

  function readMarker(text) {
    const m = /<!-- shorts:(\w+) ([\s\S]*?) -->/.exec(text || "");
    if (!m) return null;
    try { return { kind: m[1], ...JSON.parse(m[2]) }; } catch { return { kind: m[1] }; }
  }

  /** 이슈와 댓글로 지금 상태를 판단한다. */
  function statusOf(issue, comments) {
    let last = null, lastAt = 0, lastPreview = null, userAt = new Date(issue.created_at).getTime();
    for (const c of comments) {
      const at = new Date(c.created_at).getTime();
      if (c.user && c.user.login === BOT) {
        const mk = readMarker(c.body);
        if (mk) { last = mk; lastAt = at; if (mk.kind === "preview") lastPreview = mk; }
      } else if ((c.body || "").trim()) {
        userAt = Math.max(userAt, at);
      }
    }
    let kind = last ? last.kind : "waiting";
    if (last && userAt > lastAt && !["published"].includes(kind)) kind = "waiting"; // 내 요청을 아직 처리 전
    if (issue.state === "closed" && kind !== "published") kind = "stopped";
    return { kind, last, preview: lastPreview, since: Math.max(userAt, kind === "working" ? lastAt : 0) };
  }

  const LABEL = {
    waiting: ["⏳", "대기 중"], working: ["🔨", "만드는 중"], preview: ["👀", "확인해 주세요"],
    approved: ["✅", "허락함"], published: ["🏆", "올림"], error: ["⚠️", "오류"], stopped: ["💤", "그만둠"],
  };

  // ── 화면 전환 ─────────────────────────────────────────────────
  function go(view) {
    if (view !== "lock" && view !== "settings" && hasVault() && !S.token) view = "lock";
    $$("[data-view]").forEach((el) => (el.hidden = el.dataset.view !== view));
    $$("[data-tab]").forEach((b) => b.classList.toggle("on", b.dataset.tab === view));
    if (view !== "detail") stopPoll();
    if (view === "home") loadList();
    if (view === "settings") loadSettings();
    if (view === "stats") loadStats();
    if (view === "make") { step(1); refreshPolishDefault(); }
    window.scrollTo({ top: 0 });
  }
  $$("[data-tab]").forEach((b) => b.addEventListener("click", () => go(b.dataset.tab)));
  document.addEventListener("click", (e) => { const b = e.target.closest("[data-go]"); if (b) go(b.dataset.go); });

  function toast(text, ms = 2600) {
    const t = document.createElement("div");
    t.className = "toast"; t.textContent = text; document.body.append(t);
    setTimeout(() => t.remove(), ms);
  }
  function msg(el, text, kind = "") { el.textContent = text || ""; el.className = "msg " + kind; }

  function setConn() {
    const ok = !!(S.login && hasVault());
    $("#conn").textContent = ok ? `● ${S.login}` : "연결 전";
    $("#conn").classList.toggle("ok", ok);
    $("#setup-card").hidden = ok || hasVault();
  }

  // ── 홈: 레벨·목록 ─────────────────────────────────────────────
  const LEVELS = ["새싹", "루키", "크리에이터", "프로", "스타", "레전드"];
  async function loadList() {
    setConn();
    if (!S.token) { renderList([]); return; }
    try {
      const issues = (await gh(`${R()}/issues?state=all&per_page=40&creator=${encodeURIComponent(S.login)}`)).filter(isShorts);
      const withStatus = await Promise.all(issues.map(async (i) => {
        const comments = i.comments ? await gh(`${R()}/issues/${i.number}/comments?per_page=100`).catch(() => []) : [];
        return { issue: i, comments, status: statusOf(i, comments) };
      }));
      S.shorts = withStatus;
      renderList(withStatus);
    } catch (err) { toast(err.message, 4000); }
  }

  function renderList(items) {
    const made = items.filter((x) => x.status.preview || ["published", "approved"].includes(x.status.kind)).length;
    const pub = items.filter((x) => x.status.kind === "published").length;
    const wait = items.filter((x) => x.status.kind === "preview").length;
    const level = Math.floor(made / 3) + 1;
    $("#lv").textContent = `Lv.${level} ${LEVELS[Math.min(level - 1, LEVELS.length - 1)]} 크리에이터`;
    $("#xp").style.width = `${((made % 3) / 3) * 100 || 4}%`;
    $("#xp-text").textContent = `다음 레벨까지 영상 ${3 - (made % 3)}편`;
    $("#hero-title").textContent = wait ? `확인할 영상이 ${wait}편 있어요` : made ? "다음 이야기를 들려주세요" : "첫 쇼츠를 만들어 볼까요?";
    $("#st-made").textContent = made; $("#st-pub").textContent = pub; $("#st-wait").textContent = wait;

    const list = $("#list"); list.replaceChildren();
    $("#list-empty").hidden = items.length > 0;
    for (const x of items) {
      const [emo, label] = LABEL[x.status.kind] || ["•", x.status.kind];
      const li = document.createElement("li");
      li.innerHTML = `<span class="emoji"></span><span class="t"><b></b><small></small></span><span class="badge"></span>`;
      li.querySelector(".emoji").textContent = emo;
      li.querySelector("b").textContent = topicOf(x.issue);
      li.querySelector("small").textContent = new Date(x.issue.created_at).toLocaleDateString("ko-KR", { month: "long", day: "numeric" });
      const badge = li.querySelector(".badge"); badge.textContent = label; badge.classList.add(x.status.kind);
      li.addEventListener("click", () => openDetail(x.issue.number));
      list.append(li);
    }
  }
  $("#refresh").addEventListener("click", () => { loadList(); toast("새로 고침"); });

  // ── 만들기 ────────────────────────────────────────────────────
  function step(n) {
    $$("[data-step]").forEach((el) => (el.hidden = el.dataset.step !== String(n)));
    const focus = { 1: "#topic", 2: "#story" }[n];
    if (focus) setTimeout(() => $(focus).focus(), 60);
  }
  $$("[data-step-go]").forEach((b) => b.addEventListener("click", () => {
    const to = Number(b.dataset.stepGo);
    if (to === 2 && !$("#topic").value.trim()) return $("#topic").focus();
    if (to === 3 && $("#story").value.trim().length < 5) { toast("이야기를 조금 더 들려주세요"); return $("#story").focus(); }
    step(to);
  }));
  $("#topic").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); $('[data-step-go="2"]').click(); } });
  for (const id of ["#len", "#voice", "#bg"]) {
    $(id).addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      $$(id + " button").forEach((x) => x.classList.toggle("sel", x === b));
    });
  }
  const picked = (id) => ($(id + " button.sel") || {}).dataset?.v;

  // Claude와 Higgsfield 중 하나만 있어도 된다: 누가 무엇을 맡는지
  const writerName = () => (S.secrets.has("ANTHROPIC_API_KEY") ? "Claude" : S.secrets.has("HIGGSFIELD_KEY") ? "Higgsfield" : "");
  const painterName = () => (S.secrets.has("HIGGSFIELD_KEY") ? "Higgsfield" : S.secrets.has("ANTHROPIC_API_KEY") ? "Claude 일러스트" : "");
  const hasAny = (need) => need.split("|").some((n) => S.secrets.has(n));

  function renderCaps() {
    const rows = [
      ["✍️ 대본 다듬기", writerName() || "없음 — 이야기 그대로"],
      ["✨ AI 그림 배경", painterName() || "없음 — 기본 배경"],
      ["📷 사진 배경", S.secrets.has("PEXELS_API_KEY") ? "Pexels" : "없음"],
      ["▶️ YouTube 업로드", S.secrets.has("YOUTUBE_TOKEN") ? "연결됨" : "없음 — 허락만 기록"],
    ];
    const ul = $("#caps");
    ul.replaceChildren();
    for (const [what, who] of rows) {
      const li = document.createElement("li");
      const b = document.createElement("b");
      b.textContent = what;
      const span = document.createElement("span");
      span.textContent = who;
      span.className = who.startsWith("없음") ? "" : "on";
      li.append(b, span);
      ul.append(li);
    }
  }

  function refreshBackgrounds() {
    $$("#bg button[data-need]").forEach((b) => {
      b.disabled = !hasAny(b.dataset.need);
      if (b.disabled && b.classList.contains("sel")) { b.classList.remove("sel"); $('#bg [data-v="기본"]').classList.add("sel"); }
    });
    const missing = $$("#bg button:disabled").map((b) => b.textContent.trim());
    $("#bg-hint").textContent = missing.length ? `${missing.join(", ")}: 설정 → 키 보관함에 키를 넣으면 쓸 수 있어요.` : "";
  }

  function refreshPolishDefault() {
    refreshBackgrounds();
    if (S.token && S.secrets.size === 0) return; // 아직 확인 전이면 그대로
    const who = writerName();
    $("#polish").checked = !!who;
    $("#polish").disabled = !who;
    $("#polish-hint").textContent = who ? `${who}가 내 말은 살리고 순서와 훅만 다듬어요.`
      : "설정 → 키 보관함에 Claude 또는 Higgsfield 키를 넣으면 켤 수 있어요. 꺼져 있으면 이야기를 그대로 씁니다.";
  }

  $("#make-go").addEventListener("click", async () => {
    const background = picked("#bg");
    if (background.startsWith("AI") && !confirm(painterName() === "Higgsfield"
      ? "AI 그림 배경은 Higgsfield 크레딧을 써요 (영상 한 편에 그림 최대 8장). 만들까요?"
      : "Claude가 장면 그림(일러스트)을 그려요. Claude API 사용량이 조금 늘어요. 만들까요?")) return;
    const btn = $("#make-go"); btn.disabled = true; msg($("#make-msg"), "");
    try {
      const topic = $("#topic").value.trim();
      const issue = await gh(`${R()}/issues`, {
        method: "POST",
        body: {
          title: "🎬 " + topic,
          body: issueBody({ topic, story: $("#story").value.trim(), length: picked("#len"), voice: picked("#voice"),
            polish: $("#polish").checked, tone: $("#tone").value.trim(), background }),
        },
      });
      $("#topic").value = ""; $("#story").value = ""; $("#tone").value = "";
      toast("제작 시작! 🔨");
      openDetail(issue.number, issue);
    } catch (err) { msg($("#make-msg"), err.message, "err"); }
    finally { btn.disabled = false; }
  });

  // 음성 입력
  const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (Rec) {
    const rec = new Rec(); rec.lang = "ko-KR"; rec.continuous = true; rec.interimResults = true;
    let base = "", on = false;
    $("#mic").hidden = false;
    rec.onresult = (e) => {
      let text = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        text += e.results[i][0].transcript;
        if (e.results[i].isFinal) { base += text.trim() + " "; text = ""; }
      }
      $("#story").value = (base + text).trimStart();
    };
    rec.onend = () => { if (on) try { rec.start(); } catch {} };
    rec.onerror = (e) => { if (e.error === "not-allowed") { on = false; $("#mic").classList.remove("rec"); $("#mic-hint").textContent = "마이크 권한을 허용해 주세요"; } };
    $("#mic-btn").addEventListener("click", () => {
      on = !on; $("#mic").classList.toggle("rec", on);
      $("#mic-btn").textContent = on ? "⏹ 그만" : "🎤 말로 하기";
      if (on) { base = $("#story").value ? $("#story").value.trim() + " " : ""; rec.start(); } else rec.stop();
    });
  }

  // ── 영상 하나 (진행·확인·허락) ─────────────────────────────────
  const STAGES = [[0, "대기열에 들어갔어요"], [25, "대본을 쓰는 중"], [80, "목소리를 입히는 중"], [140, "화면을 그리는 중"], [200, "영상을 합치는 중"]];
  let videoKey = null;

  async function openDetail(number, issue) {
    go("detail");
    S.current = number; videoKey = null;
    $("#d-video").removeAttribute("src");
    msg($("#d-msg"), "");
    $("#d-title").textContent = issue ? topicOf(issue) : "불러오는 중…";
    await refreshDetail();
  }

  async function refreshDetail() {
    const n = S.current; if (!n) return;
    try {
      const [issue, comments] = await Promise.all([gh(`${R()}/issues/${n}`), gh(`${R()}/issues/${n}/comments?per_page=100`)]);
      if (S.current !== n) return;
      renderDetail(issue, comments, statusOf(issue, comments));
    } catch (err) { msg($("#d-msg"), err.message, "err"); }
  }

  function renderDetail(issue, comments, st) {
    $("#d-title").textContent = topicOf(issue);
    const [emo, label] = LABEL[st.kind] || ["", st.kind];
    const badge = $("#d-badge"); badge.className = "badge " + st.kind; badge.textContent = `${emo} ${label}`;
    const busy = st.kind === "waiting" || st.kind === "working";
    $("#d-working").hidden = !busy;
    $("#d-preview").hidden = busy || !st.preview || st.kind === "stopped";
    $("#d-done").hidden = !["published", "approved"].includes(st.kind);
    $("#d-actions").hidden = st.kind !== "preview" && st.kind !== "error";
    msg($("#d-msg"), "");

    if (busy) {
      startPoll();
      const elapsed = Math.max(0, (Date.now() - st.since) / 1000);
      $("#d-working-title").textContent = st.preview ? "요청대로 다시 만드는 중" : "영상을 만들고 있어요";
      const ul = $("#stages"); ul.replaceChildren();
      STAGES.forEach(([t, text], i) => {
        const next = STAGES[i + 1] ? STAGES[i + 1][0] : Infinity;
        const li = document.createElement("li");
        li.textContent = (elapsed >= next ? "✔ " : elapsed >= t ? "▶ " : "· ") + text;
        li.className = elapsed >= next ? "done" : elapsed >= t ? "now" : "";
        ul.append(li);
      });
      $("#d-bar").style.width = `${Math.min(95, (elapsed / 260) * 100)}%`;
      if (elapsed > 900) msg($("#d-msg"), "평소보다 오래 걸리고 있어요. 저장소의 Actions 탭에서 진행 상황을 확인해 보세요.", "err");
    } else {
      stopPoll();
    }

    if (st.preview && !busy) showPreview(st.preview);
    if (st.kind === "error") msg($("#d-msg"), "⚠️ " + (st.last.message || "만들지 못했어요."), "err");
    $("#d-retry-row").hidden = !(st.kind === "error" && !st.preview);
    if (st.kind === "stopped") msg($("#d-msg"), "그만둔 영상이에요.");
    if (st.kind === "published") {
      $("#d-done-title").textContent = st.last.publish_at ? "예약했어요!" : "올렸어요!";
      $("#d-done-text").replaceChildren();
      const a = document.createElement("a"); a.href = st.last.youtube; a.target = "_blank"; a.rel = "noopener"; a.textContent = "YouTube에서 보기 ▶";
      $("#d-done-text").append(a);
      if (sessionStorage.getItem("ss.cel") !== String(issue.number)) { confetti(); try { sessionStorage.setItem("ss.cel", issue.number); } catch {} }
    }
    if (st.kind === "approved") {
      $("#d-done-title").textContent = "허락했어요";
      $("#d-done-text").textContent = "YouTube 토큰을 키 보관함에 넣으면 다음부터 바로 올라가요. 그 전에 허락한 영상은 매일 자동 업로드가 켜져 있을 때 차례로 올라갑니다.";
    }
    $("#d-allow").textContent = S.secrets.has("YOUTUBE_TOKEN") ? "✅ 허락하고 올리기" : "✅ 허락하기";
  }

  async function showPreview(p) {
    $("#d-notes").replaceChildren();
    for (const n of p.notes || []) { const li = document.createElement("li"); li.textContent = n; $("#d-notes").append(li); }
    $("#d-script").textContent = p.script || "";
    if (videoKey === p.asset) return;
    videoKey = p.asset;
    const video = $("#d-video");
    if (!S.private) { video.src = p.url; return; }
    try { // 비공개 저장소: 토큰으로 받아서 재생
      const rel = await gh(`${R()}/releases/tags/previews`);
      const asset = rel.assets.find((a) => a.name === p.asset);
      const res = await fetch(asset.url, { headers: { Authorization: "Bearer " + S.token, Accept: "application/octet-stream" } });
      if (!res.ok) throw new Error();
      video.src = URL.createObjectURL(await res.blob());
    } catch {
      msg($("#d-msg"), "비공개 저장소라 여기서 재생하지 못했어요. GitHub 앱에서 이슈를 열어 '영상 보기'를 눌러 주세요.", "err");
    }
  }

  async function comment(text) {
    await gh(`${R()}/issues/${S.current}/comments`, { method: "POST", body: { body: text } });
    await refreshDetail();
  }
  $("#d-allow").addEventListener("click", async (e) => {
    const up = S.secrets.has("YOUTUBE_TOKEN");
    if (!confirm(up ? "이 영상을 YouTube에 올릴까요?\n끝까지 보고 내용·자막·소리를 확인했는지 한 번 더 확인해 주세요." : "이 영상을 허락할까요?")) return;
    e.target.disabled = true;
    try { await comment("허락"); toast("허락했어요! 올리는 중 🚀"); } catch (err) { msg($("#d-msg"), err.message, "err"); }
    finally { e.target.disabled = false; }
  });
  $("#d-fix-go").addEventListener("click", async (e) => {
    const text = $("#d-fix").value.trim();
    if (!text) return $("#d-fix").focus();
    e.target.disabled = true;
    try {
      const hasPreview = !$("#d-preview").hidden;
      await comment(hasPreview ? text : `다시\n${text}`);
      $("#d-fix").value = ""; $("#d-fix-box").open = false; toast("다시 만드는 중 🔨");
    } catch (err) { msg($("#d-msg"), err.message, "err"); }
    finally { e.target.disabled = false; }
  });
  $("#d-stop").addEventListener("click", async () => {
    if (!confirm("이 영상을 그만둘까요? (나중에 GitHub에서 다시 열 수 있어요)")) return;
    try { await gh(`${R()}/issues/${S.current}`, { method: "PATCH", body: { state: "closed" } }); go("home"); }
    catch (err) { msg($("#d-msg"), err.message, "err"); }
  });

  $("#d-retry").addEventListener("click", async (e) => {
    e.target.disabled = true;
    try { await comment("만들기"); toast("다시 만드는 중 🔨"); } catch (err) { msg($("#d-msg"), err.message, "err"); }
    finally { e.target.disabled = false; }
  });

  function startPoll() { if (!S.poll) S.poll = setInterval(refreshDetail, 8000); }
  function stopPoll() { clearInterval(S.poll); S.poll = null; }
  document.addEventListener("visibilitychange", () => { if (!document.hidden && S.current && !$('[data-view="detail"]').hidden) refreshDetail(); });

  // ── 📊 통계 (서버가 모아 둔 stats/summary.json 을 읽는다) ──────────
  const nf = new Intl.NumberFormat("ko-KR");
  const fmt = (n) => (n === null || n === undefined ? "–" : nf.format(Math.round(n)));
  const sec = (n) => (n === null || n === undefined ? "–" : n >= 60 ? `${Math.floor(n / 60)}분 ${Math.round(n % 60)}초` : `${Math.round(n * 10) / 10}초`);

  async function loadStats() {
    msg($("#st-msg"), "");
    if (!S.token) { $("#st-empty").hidden = false; return; }
    try {
      const res = await gh(`${R()}/contents/stats/summary.json`, { raw: true });
      if (res.status === 404) { renderStats({ videos: [] }); return; }
      if (!res.ok) throw new Error(`통계를 불러오지 못했어요 (${res.status})`);
      const file = await res.json();
      const bytes = Uint8Array.from(atob(file.content.replace(/\n/g, "")), (c) => c.charCodeAt(0));
      renderStats(JSON.parse(new TextDecoder().decode(bytes)));
    } catch (err) { msg($("#st-msg"), err.message, "err"); }
  }

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  function sparkline(daily) {
    const NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", "0 0 300 56"); svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("class", "spark"); svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", `일별 조회수 ${daily.length}일`);
    const vals = daily.map((d) => d.views);
    if (vals.length < 2) return svg;
    const max = Math.max(...vals, 1), step = 300 / (vals.length - 1);
    const pts = vals.map((v, i) => [i * step, 52 - (v / max) * 46]);
    const line = document.createElementNS(NS, "polyline");
    line.setAttribute("points", pts.map((p) => p.join(",")).join(" "));
    const area = document.createElementNS(NS, "polygon");
    area.setAttribute("points", `0,56 ${pts.map((p) => p.join(",")).join(" ")} 300,56`);
    const dot = document.createElementNS(NS, "circle");
    const last = pts[pts.length - 1];
    dot.setAttribute("cx", last[0]); dot.setAttribute("cy", last[1]); dot.setAttribute("r", 3.5);
    svg.append(area, line, dot);
    return svg;
  }

  function renderStats(data) {
    const videos = data.videos || [];
    $("#st-empty").hidden = videos.length > 0;
    $("#st-updated").textContent = data.updated_at
      ? `마지막으로 모은 때: ${new Date(data.updated_at).toLocaleString("ko-KR", { month: "long", day: "numeric", hour: "numeric", minute: "2-digit" })} · 매일 아침 자동`
      : "매일 아침 6시 43분에 YouTube에서 자동으로 모아요.";
    const totals = $("#st-totals"); totals.replaceChildren();
    const withAvg = videos.filter((v) => v.avg_view_pct !== null && v.avg_view_pct !== undefined);
    [["총 조회수", fmt(videos.reduce((a, v) => a + (v.views || 0), 0))],
     ["올린 영상", fmt(videos.length)],
     ["평균 시청 비율", withAvg.length ? `${Math.round(withAvg.reduce((a, v) => a + v.avg_view_pct, 0) / withAvg.length)}%` : "–"]]
      .forEach(([label, value]) => { const d = el("div"); d.append(el("b", "", value), el("small", "", label)); totals.append(d); });

    const list = $("#st-list"); list.replaceChildren();
    for (const v of videos) {
      const card = el("div", "card vstat");
      card.append(el("h3", "", v.title || v.name),
        el("p", "when", `${new Date(v.published_at).toLocaleDateString("ko-KR", { month: "long", day: "numeric" })} 올림 · ${v.days_since}일째`));
      const big = el("div", "big", fmt(v.views)); big.append(el("small", "", "조회"));
      card.append(big);
      if ((v.daily || []).length >= 2) card.append(sparkline(v.daily));

      const m = el("div", "metrics");
      const box = (label, value, extra) => { const d = el("div"); d.append(el("small", "", label), el("b", "", value)); if (extra) d.append(extra); m.append(d); };
      const pct = v.avg_view_pct;
      const bar = el("div", "retention"); const fill = el("span"); fill.style.width = `${Math.min(100, pct || 0)}%`; bar.append(fill);
      box("평균 시청 시간", v.length_sec ? `${sec(v.avg_view_sec)} / ${sec(v.length_sec)}` : sec(v.avg_view_sec));
      box("끝까지 본 비율(평균)", pct === null || pct === undefined ? "–" : `${pct}%`, pct === null || pct === undefined ? null : bar);
      box("좋아요 · 댓글", `${fmt(v.likes)} · ${fmt(v.comments)}`);
      box("공유 · 구독 증가", `${fmt(v.shares)} · ${fmt(v.subscribers_gained)}`);
      card.append(m);

      const p = v.projected || {};
      const proj = el("div", "proj");
      const parts = [];
      if (p.d7 !== null && p.d7 !== undefined) parts.push(`7일째 약 ${fmt(p.d7)}회`);
      if (p.d30 !== null && p.d30 !== undefined) parts.push(`30일째 약 ${fmt(p.d30)}회`);
      if (parts.length) {
        proj.append("📈 예상 조회수 ", el("b", "", parts.join(" · ")),
          el("small", "", "최근 일별 조회수가 줄어드는 속도로 계산한 추정치예요. 추천에 다시 걸리면 크게 달라질 수 있어요."));
        card.append(proj);
      }
      if (v.note) card.append(el("p", "note", v.note));
      if (v.youtube && /^https:\/\//.test(v.youtube)) {
        const links = el("p", "links");
        const a = el("a", "", "YouTube에서 보기 ▶"); a.href = v.youtube; a.target = "_blank"; a.rel = "noopener";
        links.append(a); card.append(links);
      }
      list.append(card);
    }
  }

  $("#st-refresh").addEventListener("click", async (e) => {
    e.target.disabled = true; msg($("#st-msg"), "");
    try {
      const branch = (await gh(R())).default_branch;
      await gh(`${R()}/actions/workflows/stats.yml/dispatches`, { method: "POST", body: { ref: branch } });
      msg($("#st-msg"), "모으기 시작했어요. 1~2분 뒤 ↻ 를 다시 누르면 새 통계가 보여요.", "ok");
    } catch (err) {
      msg($("#st-msg"), /권한/.test(err.message)
        ? "지금 모으려면 토큰에 Actions 읽기·쓰기 권한이 필요해요. 없어도 매일 아침 자동으로 모아요."
        : err.message, "err");
    } finally { e.target.disabled = false; setTimeout(loadStats, 90000); }
  });

  // ── ▶️ YouTube 연결: 데스크톱 OAuth 클라이언트 + PKCE, 루프백 주소를 붙여 넣어 마무리 ──
  // client_secret·토큰은 이 브라우저와 Google 사이에서만 오가고, 결과는 저장소 Secrets에 암호화해 저장한다.
  const YT_SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly", "https://www.googleapis.com/auth/yt-analytics.readonly"];
  const YT_REDIRECT = "http://127.0.0.1:53682/";
  let ytClient = null; // {client_id, client_secret} — 메모리에만
  const b64url = (u8) => btoa(String.fromCharCode(...u8)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const randomText = (n) => b64url(crypto.getRandomValues(new Uint8Array(n)));
  const sess = {
    get(k) { try { return sessionStorage.getItem("ss.yt." + k) || ""; } catch { return ""; } },
    set(k, v) { try { v ? sessionStorage.setItem("ss.yt." + k, v) : sessionStorage.removeItem("ss.yt." + k); } catch {} },
  };

  function ytStep(n) {
    $("#yt-s2").hidden = n < 2; $("#yt-s3").hidden = n < 2;
    const has = S.secrets.has("YOUTUBE_TOKEN");
    $("#yt-state").textContent = has ? "✓ 연결돼 있어요 (다시 하면 새 연결로 바뀌어요)" : "아직 연결 전";
    $("#yt-state").className = "state" + (has ? " ok" : "");
  }

  $("#yt-file").addEventListener("change", async (e) => {
    msg($("#yt-msg"), "");
    const file = e.target.files[0]; e.target.value = "";
    if (!file) return;
    try {
      if (file.size > 20000) throw new Error("파일이 너무 커요. Google Cloud에서 받은 JSON 파일이 맞는지 확인해 주세요.");
      const data = JSON.parse(await file.text());
      const c = data.installed || data.web;
      if (!c || !c.client_id || !c.client_secret) throw new Error("OAuth 클라이언트 JSON이 아니에요. '사용자 인증 정보 → OAuth 클라이언트 ID'에서 받은 파일인지 확인해 주세요.");
      if (!data.installed) throw new Error("'데스크톱 앱' 유형으로 만든 클라이언트가 필요해요. 사용자 인증 정보에서 유형을 데스크톱 앱으로 새로 만들어 주세요.");
      ytClient = { client_id: c.client_id, client_secret: c.client_secret };
      const verifier = randomText(48), state = randomText(16);
      const challenge = b64url(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier))));
      sess.set("verifier", verifier); sess.set("state", state);
      const q = new URLSearchParams({
        client_id: c.client_id, redirect_uri: YT_REDIRECT, response_type: "code", scope: YT_SCOPES.join(" "),
        access_type: "offline", prompt: "consent", include_granted_scopes: "true",
        code_challenge: challenge, code_challenge_method: "S256", state,
      });
      $("#yt-login").href = "https://accounts.google.com/o/oauth2/v2/auth?" + q;
      ytStep(2);
      msg($("#yt-msg"), "파일을 읽었어요. 2번 버튼으로 로그인해 주세요.", "ok");
    } catch (err) {
      msg($("#yt-msg"), err instanceof SyntaxError ? "JSON 파일을 읽지 못했어요." : err.message, "err");
    }
  });

  $("#yt-finish").addEventListener("click", async (e) => {
    msg($("#yt-msg"), "");
    let url;
    try { url = new URL($("#yt-url").value.trim()); } catch { return msg($("#yt-msg"), "주소창 주소 전체를 붙여 넣어 주세요.", "err"); }
    const p = url.searchParams;
    if (p.get("error")) return msg($("#yt-msg"), p.get("error") === "access_denied" ? "허용하지 않으셨어요. 2번부터 다시 해 주세요." : `Google 오류: ${p.get("error")}`, "err");
    const code = p.get("code");
    if (!code) return msg($("#yt-msg"), "주소에 code= 가 없어요. '연결할 수 없음' 화면의 주소를 복사했는지 확인해 주세요.", "err");
    if (!ytClient || p.get("state") !== sess.get("state")) return msg($("#yt-msg"), "다른 시도의 주소예요. 1번 파일 고르기부터 다시 해 주세요.", "err");
    e.target.disabled = true; msg($("#yt-msg"), "연결하는 중…");
    try {
      const res = await fetch("https://oauth2.googleapis.com/token", {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({ grant_type: "authorization_code", code, redirect_uri: YT_REDIRECT,
          client_id: ytClient.client_id, client_secret: ytClient.client_secret, code_verifier: sess.get("verifier") }),
      });
      const t = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(t.error === "invalid_grant" ? "로그인 시간이 지났거나 이미 쓴 주소예요. 2번부터 다시 해 주세요." : `Google 오류: ${t.error_description || t.error || res.status}`);
      if (!t.refresh_token) throw new Error("오래 쓸 수 있는 토큰을 못 받았어요. myaccount.google.com/permissions 에서 '쇼츠 스튜디오' 권한을 삭제한 뒤 2번부터 다시 해 주세요.");
      const granted = (t.scope || "").split(" ");
      const token = JSON.stringify({
        token: t.access_token, refresh_token: t.refresh_token, token_uri: "https://oauth2.googleapis.com/token",
        client_id: ytClient.client_id, client_secret: ytClient.client_secret, scopes: granted,
        universe_domain: "googleapis.com", account: "",
        expiry: new Date(Date.now() + (t.expires_in || 3600) * 1000).toISOString().replace(/\.\d+Z$/, "Z"),
      });
      const pk = await gh(`${R()}/actions/secrets/public-key`);
      await gh(`${R()}/actions/secrets/YOUTUBE_TOKEN`, { method: "PUT", body: { encrypted_value: window.encryptSecret(token, pk.key), key_id: pk.key_id } });
      S.secrets.add("YOUTUBE_TOKEN");
      const missing = YT_SCOPES.filter((s) => !granted.includes(s));
      msg($("#yt-msg"), missing.length
        ? "✓ 연결했어요. 다만 일부 권한(통계 등)을 체크하지 않으셨어요. 통계까지 보려면 2번부터 다시 하면서 모두 체크해 주세요."
        : "✓ YouTube를 연결했어요! 이제 허락한 영상이 내 채널에 올라가고, 📊 통계도 모여요.", missing.length ? "" : "ok");
      $("#yt-url").value = ""; ytClient = null; sess.set("verifier", ""); sess.set("state", "");
      ytStep(1); renderKeys(); renderCaps(); toast("YouTube 연결 완료 ▶️");
    } catch (err) { msg($("#yt-msg"), err.message, "err"); }
    finally { e.target.disabled = false; }
  });

  // ── 설정 ─────────────────────────────────────────────────────
  const KEYS = [
    { name: "ANTHROPIC_API_KEY", title: "Claude API 키", ph: "sk-ant-…", hint: "대본 다듬기·요청대로 고치기. Higgsfield 키가 없으면 AI 그림(일러스트)도 그려요.",
      link: ["키 만들기", "https://console.anthropic.com/settings/keys"], check: (v) => /^sk-ant-/.test(v) || "sk-ant- 로 시작하는 키인지 확인해 주세요." },
    { name: "HIGGSFIELD_KEY", title: "Higgsfield 키", pair: ["API Key", "API Secret"],
      hint: "AI 그림 배경(크레딧 사용). Claude 키가 없으면 대본 다듬기도 맡아요 (Agent API 권한 필요).", link: ["키 만들기", "https://cloud.higgsfield.ai/"],
      check: (v) => /^[^\s:]+:[^\s:]+$/.test(v) || "API Key와 Secret을 둘 다 넣어 주세요." },
    { name: "YOUTUBE_TOKEN", title: "YouTube 토큰", ph: '{"refresh_token": …} 전체를 붙여 넣기', area: true,
      hint: "보통은 위의 ▶️ YouTube 연결로 넣어요. 컴퓨터에서 만든 토큰 파일이 있으면 여기에 직접 붙여 넣어도 돼요.",
      link: ["만드는 법", `https://github.com/${S.repo}/blob/HEAD/docs/youtube.md`],
      check: (v) => { try { return !!JSON.parse(v).refresh_token || "refresh_token이 없는 JSON이에요."; } catch { return "JSON 형식이 아니에요. 파일 내용 전체를 붙여 넣어 주세요."; } } },
    { name: "PEXELS_API_KEY", title: "Pexels 키 (선택)", ph: "Pexels API 키", hint: "넣으면 배경에 무료 스톡 사진을 써요.",
      link: ["키 만들기", "https://www.pexels.com/api/"], check: () => true },
  ];

  function renderKeys() {
    const box = $("#keys"); box.replaceChildren();
    KEYS.forEach((k, i) => {
      if (i) box.append(Object.assign(document.createElement("hr"), { className: "sep" }));
      const wrap = document.createElement("div");
      wrap.innerHTML = `<div class="key"><b></b><span class="state"></span></div><p class="hint"></p>
        <div class="key-edit">${k.area ? "<textarea class=\"mono\" autocomplete=\"off\"></textarea>"
          : k.pair ? "<div class=\"pair\"><input type=\"password\" autocomplete=\"off\" autocapitalize=\"off\" spellcheck=\"false\"><input type=\"password\" autocomplete=\"off\" autocapitalize=\"off\" spellcheck=\"false\"></div>"
          : "<input type=\"password\" autocomplete=\"off\" autocapitalize=\"off\" autocorrect=\"off\" spellcheck=\"false\">"}<button>저장</button></div><p class="msg"></p>`;
      wrap.querySelector("b").textContent = k.title;
      const has = S.secrets.has(k.name);
      const state = wrap.querySelector(".state"); state.textContent = has ? "✓ 저장됨" : "비어 있음"; state.classList.toggle("ok", has);
      const hint = wrap.querySelector(".hint"); hint.textContent = k.hint + " ";
      const a = document.createElement("a"); a.href = k.link[1]; a.target = "_blank"; a.rel = "noopener"; a.textContent = k.link[0]; hint.append(a);
      const fields = [...wrap.querySelectorAll(".key-edit input, .key-edit textarea")];
      fields.forEach((f, j) => (f.placeholder = has ? "새 값으로 바꾸려면 입력" : k.pair ? k.pair[j] : k.ph));
      const field = fields[0];
      const out = wrap.querySelector(".msg");
      wrap.querySelector("button").addEventListener("click", async (e) => {
        const v = fields.map((f) => f.value.trim()).join(":").replace(/^:|:$/g, "");
        if (!fields.every((f) => f.value.trim())) return fields.find((f) => !f.value.trim()).focus();
        if (has && !confirm(`${k.title}를 새 값으로 바꿀까요? 이전 값은 지워져요.`)) return;
        const ok = k.check(v); if (ok !== true) return msg(out, ok, "err");
        e.target.disabled = true;
        try {
          const pk = await gh(`${R()}/actions/secrets/public-key`);
          await gh(`${R()}/actions/secrets/${k.name}`, { method: "PUT", body: { encrypted_value: window.encryptSecret(v, pk.key), key_id: pk.key_id } });
          fields.forEach((f) => (f.value = "")); S.secrets.add(k.name); renderKeys(); renderCaps(); refreshPolishDefault(); toast(`${k.title} 저장 완료 🔐`);
        } catch (err) { msg(out, err.message, "err"); }
        finally { e.target.disabled = false; fields.forEach((f) => (f.value = "")); }
      });
      box.append(wrap);
    });
  }

  async function loadSecrets() {
    try { S.secrets = new Set((await gh(`${R()}/actions/secrets?per_page=100`)).secrets.map((s) => s.name)); }
    catch { /* 권한이 없으면 비워 둔다 */ }
  }

  async function getVar(name) {
    const res = await gh(`${R()}/actions/variables/${name}`, { raw: true });
    return res.ok ? (await res.json()).value : "";
  }
  async function setVar(name, value) {
    const exists = (await gh(`${R()}/actions/variables/${name}`, { raw: true })).ok;
    if (!value) { if (exists) await gh(`${R()}/actions/variables/${name}`, { method: "DELETE" }); return; }
    if (exists) await gh(`${R()}/actions/variables/${name}`, { method: "PATCH", body: { name, value } });
    else await gh(`${R()}/actions/variables`, { method: "POST", body: { name, value } });
  }

  async function loadSettings() {
    $("#repo").value = S.repo;
    $("#token").value = "";
    $("#token").placeholder = hasVault() ? "연결됨 — 바꾸려면 새 토큰 입력" : "github_pat_…";
    $("#new-pin").value = ""; $("#new-pin2").value = "";
    const connected = !!(S.token && S.login);
    $("#keys-card").hidden = !connected; $("#upload-card").hidden = !connected; $("#yt-card").hidden = !connected;
    if (!connected) return;
    renderKeys(); renderCaps();
    await loadSecrets(); renderKeys(); renderCaps(); ytStep(ytClient ? 2 : 1);
    try {
      $("#privacy").value = (await getVar("YOUTUBE_PRIVACY")) || "private";
      $("#publish-at").value = (await getVar("PUBLISH_AT")) || "";
    } catch {}
  }

  $("#gh-save").addEventListener("click", async (e) => {
    const repo = $("#repo").value.trim().replace(/^https?:\/\/github\.com\//, "").replace(/\/$/, "");
    const token = $("#token").value.trim() || S.token;
    const pin = $("#new-pin").value, pin2 = $("#new-pin2").value;
    if (!/^[\w.-]+\/[\w.-]+$/.test(repo)) return msg($("#gh-msg"), "저장소는 '아이디/저장소' 형식으로 적어 주세요.", "err");
    if (!token) return msg($("#gh-msg"), "GitHub 토큰을 넣어 주세요.", "err");
    if (/^(ghp|gho|ghu|ghs)_/.test(token)) return msg($("#gh-msg"), "이 토큰은 권한이 너무 넓은 종류예요. 'Fine-grained' 토큰(github_pat_로 시작)을 이 저장소 하나에만 만들어 주세요.", "err");
    if (!/^\d{6,20}$/.test(pin)) return msg($("#gh-msg"), "앱 잠금 비밀번호를 숫자 6자리 이상으로 정해 주세요.", "err");
    if (/^(\d)\1+$/.test(pin) || "01234567890123456789".includes(pin) || "98765432109876543210".includes(pin)) return msg($("#gh-msg"), "같은 숫자나 연속된 숫자는 쓸 수 없어요.", "err");
    if (pin !== pin2) return msg($("#gh-msg"), "두 비밀번호가 달라요.", "err");
    e.target.disabled = true; msg($("#gh-msg"), "확인하는 중…");
    const prev = { token: S.token, repo: S.repo };
    S.token = token; S.repo = repo;
    try {
      const [user, info] = await Promise.all([gh("/user"), gh(`/repos/${repo}`)]);
      S.login = user.login; S.private = !!info.private;
      await sealToken(token, pin);
      store.set("repo", repo); store.set("login", user.login); store.set("private", S.private ? "1" : "");
      $("#token").value = ""; $("#new-pin").value = ""; $("#new-pin2").value = "";
      setConn();
      msg($("#gh-msg"), `✓ ${user.login} 님으로 연결했어요.` + (S.private ? "" :
        "\n⚠️ 공개 저장소라 이야기·대본·미리보기 영상을 누구나 볼 수 있어요. (API 키는 암호화돼서 안전합니다)"), S.private ? "ok" : "");
      await loadSettings();
      toast("연결 완료! 🎉");
    } catch (err) {
      Object.assign(S, prev);
      msg($("#gh-msg"), err.message, "err");
    } finally { e.target.disabled = false; }
  });

  $("#up-save").addEventListener("click", async (e) => {
    e.target.disabled = true; msg($("#up-msg"), "");
    try {
      await setVar("YOUTUBE_PRIVACY", $("#privacy").value === "private" ? "" : $("#privacy").value);
      await setVar("PUBLISH_AT", $("#publish-at").value);
      msg($("#up-msg"), "✓ 저장했어요.", "ok");
    } catch (err) { msg($("#up-msg"), err.message, "err"); }
    finally { e.target.disabled = false; }
  });

  $("#logout").addEventListener("click", () => {
    if (!confirm("이 기기에서 GitHub 연결을 끊을까요? (저장소의 키와 영상은 그대로 남아요)")) return;
    wipe(); loadSettings(); toast("연결을 끊었어요");
  });
  $("#lock-now").addEventListener("click", () => { if (hasVault()) lock(); });

  // ── 축하 꽃가루 ───────────────────────────────────────────────
  function confetti() {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const c = $("#confetti"), ctx = c.getContext("2d");
    c.hidden = false; c.width = innerWidth * devicePixelRatio; c.height = innerHeight * devicePixelRatio;
    ctx.scale(devicePixelRatio, devicePixelRatio);
    const colors = ["#ff7a3d", "#ffb23d", "#ff4f7b", "#8f7bff", "#4ee0a0"];
    const bits = Array.from({ length: 120 }, () => ({
      x: innerWidth / 2, y: innerHeight / 3, vx: (Math.random() - .5) * 12, vy: Math.random() * -12 - 4,
      s: 6 + Math.random() * 6, r: Math.random() * 6, c: colors[(Math.random() * colors.length) | 0],
    }));
    let frame = 0;
    (function tick() {
      ctx.clearRect(0, 0, innerWidth, innerHeight);
      for (const b of bits) { b.x += b.vx; b.y += b.vy; b.vy += .35; b.r += .1; ctx.save(); ctx.translate(b.x, b.y); ctx.rotate(b.r); ctx.fillStyle = b.c; ctx.fillRect(-b.s / 2, -b.s / 4, b.s, b.s / 2); ctx.restore(); }
      if (++frame < 120) requestAnimationFrame(tick); else { c.hidden = true; ctx.setTransform(1, 0, 0, 1, 0, 0); }
    })();
  }

  // ── 시작 ─────────────────────────────────────────────────────
  setConn();
  go(hasVault() ? "lock" : "settings");
})();

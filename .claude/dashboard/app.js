"use strict";
// 하네스 대시보드 화면. /api/state를 1초마다 읽어 그린다. 받은 글은 모두 textContent로만 넣는다(HTML로 해석하지 않음).

const $ = (id) => document.getElementById(id);
const POLL_MS = 1000;
const STATUS_KO = { CONTINUE: "진행 중", GATE: "관문 대기", BLOCKED: "멈춤", DONE: "완료" };
const GATE_TEXT = { passed: "통과", pending: "대기", stale: "재승인 필요", cancelled: "취소", held: "보류", skipped: "생략" };
const JOB_TEXT = { running: "검토 중", ok: "끝남", failed: "실패", stopped: "결과 없이 멈춤" };

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
function setText(e, t) { t = t == null ? "" : String(t); if (e.textContent !== t) e.textContent = t; }
function setAttr(e, k, v) { v = v == null ? null : String(v); if (v === null) e.removeAttribute(k); else if (e.getAttribute(k) !== v) e.setAttribute(k, v); }

function fmtTok(n) {
  if (n == null) return "—";
  if (n < 10000) return n.toLocaleString("ko-KR");
  return (n / 10000).toFixed(1).replace(/\.0$/, "") + "만";
}
function fmtAge(s) {
  if (s == null) return "기록 없음";
  if (s < 5) return "방금";
  if (s < 60) return Math.floor(s) + "초 전";
  if (s < 3600) return Math.floor(s / 60) + "분 전";
  if (s < 86400) return Math.floor(s / 3600) + "시간 전";
  return Math.floor(s / 86400) + "일 전";
}
function fmtDur(s) {
  if (s == null) return "";
  s = Math.floor(s);
  if (s < 60) return s + "초";
  if (s < 3600) return Math.floor(s / 60) + "분 " + (s % 60) + "초";
  return Math.floor(s / 3600) + "시간 " + Math.floor((s % 3600) / 60) + "분";
}
function fmtSize(b) { return b < 1024 ? b + "B" : (b / 1024).toFixed(b < 10240 ? 1 : 0) + "KB"; }
function pct(v, max) { return v == null || !max ? 0 : Math.max(0, Math.min(100, (v / max) * 100)); }

// ------------------------------------------------------------ 위쪽: 프로젝트·상태·컨텍스트

function renderTop(s) {
  const p = s.project;
  setText($("project"), p.unset ? "프로젝트 이름 미설정" : p.name);
  $("project").classList.toggle("unset", p.unset);
  setText($("profile"), p.profile);
  setAttr($("profile"), "data-profile", p.profile);
  setText($("stack"), p.stack_unset ? "stack 미설정" : p.stack);
  $("demo").hidden = !s.demo;

  const w = s.status.word || "없음";
  setText($("statusWord"), w);
  setText($("statusKo"), STATUS_KO[w] || (s.status.word ? "" : "status 파일 없음"));
  setText($("statusReason"), s.status.reason);
  setAttr($("statusBox"), "data-status", STATUS_KO[w] ? w : "OTHER");
  const title = `${w} · ${p.unset ? "하네스" : p.name}`;
  if (document.title !== title) document.title = title;

  const c = s.ctx, th = c.thresholds;
  setText($("ctxNum"), c.tokens == null ? "기록 없음" : `${c.tokens.toLocaleString("ko-KR")} 토큰`);
  $("gaugeFill").style.width = pct(c.tokens, th.scale) + "%";
  const level = c.tokens == null ? "none" : c.tokens >= th.hard ? "hard" : c.tokens >= th.soft ? "soft" : c.tokens >= th.gate ? "gate" : "ok";
  setAttr($("gauge"), "data-level", level);
  setAttr($("gauge"), "aria-valuemax", th.scale);
  setAttr($("gauge"), "aria-valuenow", c.tokens ?? 0);
  setAttr($("gauge"), "aria-valuetext", c.tokens == null ? "기록 없음" : `${fmtTok(c.tokens)} 토큰, 교대 기준 ${fmtTok(th.soft)}·안전망 ${fmtTok(th.hard)}`);
  renderMarks(th);
  const bits = [];
  if (c.model) bits.push(c.effort ? `${c.model} (${c.effort})` : c.model);
  if (c.session) bits.push("세션 " + c.session);
  if (c.tool) bits.push("최근 도구 " + c.tool);
  bits.push(fmtAge(c.age));
  if (c.note) bits.push(c.note);
  setText($("ctxFoot"), bits.join(" · "));
}

let marksKey = "";
function renderMarks(th) {
  const key = [th.gate, th.soft, th.hard, th.scale].join();
  if (key === marksKey) return;
  marksKey = key;
  const g = $("gauge"), sc = $("gaugeScale");
  g.querySelectorAll(".mark").forEach((m) => m.remove());
  sc.replaceChildren();
  for (const [k, v, label] of [["gate", th.gate, "관문 뒤 교대"], ["soft", th.soft, "인계·교대"], ["hard", th.hard, "안전망"]]) {
    const m = el("div", "mark mark-" + k);
    m.style.left = pct(v, th.scale) + "%";
    m.title = `${fmtTok(v)}: ${label}`;
    g.append(m);
    const t = el("span", "tick tick-" + k, fmtTok(v));
    t.style.left = pct(v, th.scale) + "%";
    t.title = label;
    sc.append(t);
  }
  const end = el("span", "tick tick-end", fmtTok(th.scale));
  end.style.left = "100%";
  sc.append(end);
}

// ------------------------------------------------------------ 관문

const gateNodes = {};
function renderGates(list, statusWord) {
  const nav = $("gates");
  list.forEach((g, i) => {
    let n = gateNodes[g.name];
    if (!n) {
      n = el("div", "gate");
      n.append(el("span", "gate-step", String(i + 1)), el("span", "gate-name"), el("span", "gate-label"), el("span", "gate-state"));
      nav.append(n);
      gateNodes[g.name] = n;
    }
    const [, name, label, state] = n.children;
    setText(name, g.name);
    setText(label, g.label);
    let st = GATE_TEXT[g.state] || g.state;
    if (g.current && g.state === "pending") st = statusWord === "GATE" ? "확인 대기" : "다음 관문";
    if (g.state === "passed" && g.at) st += " · " + g.at.slice(5, 16);
    if (g.state === "held" && g.note) st = g.note;
    setText(state, st);
    setAttr(n, "data-state", g.state);
    n.classList.toggle("current", g.current);
    n.classList.toggle("waiting", g.current && statusWord === "GATE");
    setAttr(n, "title", g.note || null);
    setAttr(n, "aria-current", g.current ? "step" : null);
  });
}

// ------------------------------------------------------------ 오피스 보드

// 역할별 고유 책상 일러스트(인라인 SVG, 외부 자산 없음)
function svgEl(tag, attrs) {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, String(v));
  return e;
}
function buildSceneSvg(roomId) {
  const svg = svgEl("svg", { viewBox: "0 0 148 68", fill: "none" });
  // 공통 원목 책상
  svg.append(
    svgEl("rect", { x: 10, y: 54, width: 128, height: 7, rx: 2, fill: "#c8a97e" }),
    svgEl("rect", { x: 10, y: 59, width: 128, height: 2, fill: "#9d7d54" }),
    // 책상 스탠드 (작업 중이면 따뜻한 호박색으로 점등)
    svgEl("rect", { x: 18, y: 40, width: 3, height: 14, fill: "#7a7367" }),
    svgEl("polygon", { points: "13,40 26,40 23,33 16,33", class: "svg-lamp" })
  );
  if (roomId === "main") {
    // 총괄실: 넓은 설계도 + 상태 보드
    svg.append(
      svgEl("rect", { x: 36, y: 12, width: 76, height: 38, rx: 4, fill: "#ffffff", stroke: "#878074", "stroke-width": 2 }),
      svgEl("rect", { x: 40, y: 16, width: 68, height: 30, rx: 2, class: "svg-screen" }),
      svgEl("rect", { x: 46, y: 22, width: 22, height: 8, rx: 2, class: "svg-accent svg-bar" }),
      svgEl("rect", { x: 74, y: 22, width: 28, height: 8, rx: 2, fill: "#b5ae9f" }),
      svgEl("rect", { x: 46, y: 34, width: 56, height: 6, rx: 2, class: "svg-accent svg-bar svg-bar-2" }),
      svgEl("rect", { x: 118, y: 44, width: 12, height: 10, rx: 2, fill: "#d8d1c4", stroke: "#878074", "stroke-width": 1.5 })
    );
  } else if (roomId === "research-doc") {
    // 문서·조사실: 펼쳐진 노트 + 문서 뭉치
    svg.append(
      svgEl("rect", { x: 36, y: 16, width: 42, height: 38, rx: 3, fill: "#ffffff", stroke: "#878074", "stroke-width": 2 }),
      svgEl("rect", { x: 43, y: 24, width: 26, height: 3.5, rx: 1, class: "svg-accent svg-bar" }),
      svgEl("rect", { x: 43, y: 31, width: 28, height: 3.5, rx: 1, fill: "#b5ae9f" }),
      svgEl("rect", { x: 43, y: 38, width: 20, height: 3.5, rx: 1, class: "svg-accent svg-bar svg-bar-2" }),
      svgEl("rect", { x: 86, y: 28, width: 32, height: 26, rx: 2, class: "svg-screen", stroke: "#878074", "stroke-width": 1.5 }),
      svgEl("rect", { x: 92, y: 35, width: 20, height: 3, rx: 1, class: "svg-accent" }),
      svgEl("rect", { x: 92, y: 42, width: 16, height: 3, rx: 1, fill: "#9e978b" })
    );
  } else if (roomId === "backend-dev") {
    // 백엔드실: 터미널 + 서버 랙
    svg.append(
      svgEl("rect", { x: 34, y: 14, width: 56, height: 36, rx: 4, fill: "#2b2926", stroke: "#575249", "stroke-width": 2 }),
      svgEl("rect", { x: 41, y: 22, width: 34, height: 3.5, rx: 1, class: "svg-accent svg-bar" }),
      svgEl("rect", { x: 41, y: 29, width: 42, height: 3.5, rx: 1, fill: "#7a7367" }),
      svgEl("rect", { x: 41, y: 36, width: 26, height: 3.5, rx: 1, class: "svg-accent svg-bar svg-bar-2" }),
      svgEl("rect", { x: 98, y: 18, width: 24, height: 36, rx: 3, fill: "#ffffff", stroke: "#878074", "stroke-width": 2 }),
      svgEl("rect", { x: 103, y: 24, width: 14, height: 5, rx: 1, class: "svg-accent" }),
      svgEl("rect", { x: 103, y: 33, width: 14, height: 5, rx: 1, fill: "#d8d1c4" }),
      svgEl("rect", { x: 103, y: 42, width: 14, height: 5, rx: 1, fill: "#d8d1c4" })
    );
  } else if (roomId === "frontend-dev") {
    // 프론트엔드실: UI 캔버스 + 컬러 카드
    svg.append(
      svgEl("rect", { x: 36, y: 12, width: 64, height: 38, rx: 4, fill: "#ffffff", stroke: "#878074", "stroke-width": 2 }),
      svgEl("rect", { x: 40, y: 16, width: 56, height: 8, rx: 1, class: "svg-screen" }),
      svgEl("rect", { x: 40, y: 28, width: 24, height: 18, rx: 2, class: "svg-accent svg-bar" }),
      svgEl("rect", { x: 68, y: 28, width: 28, height: 8, rx: 2, fill: "#d8d1c4" }),
      svgEl("rect", { x: 68, y: 39, width: 28, height: 7, rx: 2, class: "svg-accent svg-bar svg-bar-2" }),
      svgEl("rect", { x: 108, y: 28, width: 16, height: 26, rx: 3, fill: "#ffffff", stroke: "#878074", "stroke-width": 1.8 }),
      svgEl("rect", { x: 112, y: 33, width: 8, height: 6, rx: 1, class: "svg-lamp" }),
      svgEl("rect", { x: 112, y: 42, width: 8, height: 6, rx: 1, class: "svg-accent" })
    );
  } else if (roomId === "qa") {
    // QA실: 체크리스트 클립보드 + 돋보기
    svg.append(
      svgEl("rect", { x: 42, y: 12, width: 46, height: 42, rx: 4, fill: "#ffffff", stroke: "#878074", "stroke-width": 2 }),
      svgEl("rect", { x: 56, y: 9, width: 18, height: 6, rx: 2, fill: "#878074" }),
      svgEl("rect", { x: 49, y: 22, width: 7, height: 7, rx: 1.5, class: "svg-accent" }),
      svgEl("rect", { x: 60, y: 24, width: 21, height: 3.5, rx: 1, fill: "#878074" }),
      svgEl("rect", { x: 49, y: 33, width: 7, height: 7, rx: 1.5, class: "svg-accent" }),
      svgEl("rect", { x: 60, y: 35, width: 18, height: 3.5, rx: 1, fill: "#b5ae9f" }),
      svgEl("rect", { x: 49, y: 44, width: 7, height: 5, rx: 1.5, class: "svg-accent svg-bar" }),
      svgEl("circle", { cx: 108, cy: 34, r: 11, fill: "#ffffff", stroke: "#575249", "stroke-width": 2.5 }),
      svgEl("circle", { cx: 108, cy: 34, r: 6, class: "svg-screen" }),
      svgEl("line", { x1: 116, y1: 42, x2: 124, y2: 50, stroke: "#575249", "stroke-width": 3, "stroke-linecap": "round" })
    );
  } else if (roomId === "general") {
    // 일반실: 쌓인 상자 + 공구 (방이 없는 에이전트가 모두 여기서 일함)
    svg.append(
      svgEl("rect", { x: 36, y: 30, width: 34, height: 24, rx: 2, fill: "#ffffff", stroke: "#878074", "stroke-width": 2 }),
      svgEl("rect", { x: 42, y: 36, width: 22, height: 3.5, rx: 1, class: "svg-accent svg-bar" }),
      svgEl("rect", { x: 74, y: 22, width: 30, height: 32, rx: 2, fill: "#ffffff", stroke: "#878074", "stroke-width": 2 }),
      svgEl("rect", { x: 80, y: 29, width: 18, height: 3.5, rx: 1, fill: "#b5ae9f" }),
      svgEl("rect", { x: 80, y: 36, width: 14, height: 3.5, rx: 1, class: "svg-accent svg-bar svg-bar-2" }),
      svgEl("rect", { x: 110, y: 36, width: 20, height: 18, rx: 3, class: "svg-screen", stroke: "#878074", "stroke-width": 1.5 }),
      svgEl("rect", { x: 115, y: 42, width: 10, height: 3, rx: 1, class: "svg-accent" })
    );
  } else {
    // Review실: 원문 문서 + 검토 도장
    svg.append(
      svgEl("rect", { x: 38, y: 14, width: 52, height: 40, rx: 3, fill: "#ffffff", stroke: "#878074", "stroke-width": 2 }),
      svgEl("rect", { x: 45, y: 22, width: 36, height: 3.5, rx: 1, fill: "#878074" }),
      svgEl("rect", { x: 45, y: 29, width: 32, height: 3.5, rx: 1, class: "svg-accent svg-bar" }),
      svgEl("rect", { x: 45, y: 36, width: 38, height: 3.5, rx: 1, fill: "#b5ae9f" }),
      svgEl("rect", { x: 45, y: 43, width: 24, height: 3.5, rx: 1, class: "svg-accent svg-bar svg-bar-2" }),
      svgEl("rect", { x: 100, y: 44, width: 24, height: 10, rx: 2, class: "svg-accent" }),
      svgEl("rect", { x: 106, y: 32, width: 12, height: 12, rx: 3, fill: "#878074" })
    );
  }
  return svg;
}

const roomNodes = {};
function buildRoom(r) {
  const n = el("article", "room");
  n.dataset.room = r.id;
  const plate = el("header", "plate");
  const lamp = el("span", "lamp");
  lamp.setAttribute("aria-hidden", "true");
  const names = el("div", "names");
  names.append(el("h3", "rname", r.title), el("span", "rrole", r.role));
  const spec = el("div", "rspec");
  const modelTag = el("span", "tag-model");
  const effortTag = el("span", "tag-effort");
  spec.append(modelTag, effortTag);
  const state = el("span", "rstate");
  plate.append(lamp, names, spec, state);

  const body = el("div", "room-body");
  const scene = el("div", "scene");
  scene.setAttribute("aria-hidden", "true");
  scene.append(buildSceneSvg(r.id));

  const statsWrap = el("div", "stats-wrap");
  const stats = el("dl", "stats");
  const cells = {};
  for (const [k, label] of [["tok", "토큰"], ["act", "최근 활동"], ["cnt", r.id === "main" ? "세션" : "진행"]]) {
    const d = el("div");
    const dd = el("dd");
    d.append(el("dt", null, label), dd);
    stats.append(d);
    cells[k] = dd;
  }
  const mini = el("div", "mini");
  const fill = el("div", "mini-fill");
  mini.append(fill);
  const actLine = el("div", "ract");
  const note = el("p", "rnote");
  const sub = el("ul", "sub");
  statsWrap.append(stats, mini, actLine, note, sub);
  body.append(scene, statsWrap);
  n.append(plate, body);
  n._r = { state, spec, modelTag, effortTag, cells, fill, mini, actLine, note, sub, subKey: "" };
  return n;
}

function itemNode(it, roomId) {
  const li = el("li");
  const specText = [it.model, it.effort].filter(Boolean).join("·");
  if (it.kind === "session") {
    li.append(el("span", "it-label", "세션 " + it.label), el("span", "it-meta", it.tool ? "최근 도구 " + it.tool : ""));
  } else if (it.kind === "agent") {
    li.dataset.state = it.working ? "on" : "off";
    li.append(el("span", "it-label", (roomId === "review" ? "triage " : "") + it.id + (specText ? ` (${specText})` : "")),
      el("span", "it-meta", `${fmtTok(it.tokens)} · ${fmtAge(it.age)}`));
  } else if (it.kind === "job") {
    li.dataset.state = it.state;
    li.append(el("span", "it-label", `${it.lens} 검토` + (specText ? ` (${specText})` : "")),
      el("span", "it-meta", `${JOB_TEXT[it.state] || it.state} · ${fmtDur(it.dur)}`));
  }
  return li;
}

function renderBoard(rooms) {
  const board = $("board");
  for (const r of rooms) {
    let n = roomNodes[r.id];
    if (!n) { n = buildRoom(r); board.append(n); roomNodes[r.id] = n; }
    const x = n._r;
    n.classList.toggle("on", r.working && !r.disabled);
    n.classList.toggle("disabled", r.disabled);
    setText(x.state, r.disabled ? "사용 안 함" : r.working ? "작업 중" : "대기");
    setText(x.modelTag, r.model || "");
    x.modelTag.hidden = !r.model;
    setText(x.effortTag, r.effort || "");
    setAttr(x.effortTag, "data-effort", r.effort || null);
    x.effortTag.hidden = !r.effort;
    x.spec.hidden = !r.model && !r.effort;
    setText(x.cells.tok, fmtTok(r.tokens));
    setAttr(x.cells.tok, "title", r.tokens == null ? null : `${r.tokens.toLocaleString("ko-KR")} / 기준 ${r.limit.toLocaleString("ko-KR")}`);
    setText(x.cells.act, fmtAge(r.age));
    let cnt;
    if (r.id === "main") cnt = (r.items[0] && r.items[0].label) || "—";
    else if (r.id === "review") cnt = [r.jobs_running && `검토 ${r.jobs_running}건`, r.count && `triage ${r.count}`].filter(Boolean).join(" · ") || "—";
    else cnt = r.count ? `${r.count}개 작업 중` : "—";
    setText(x.cells.cnt, cnt);
    x.fill.style.width = pct(r.tokens, r.limit) + "%";
    setAttr(x.mini, "data-level", r.tokens != null && r.tokens >= r.limit ? "over" : r.tokens != null && r.tokens >= r.limit * 0.8 ? "near" : "ok");
    setAttr(x.mini, "title", `기준 ${fmtTok(r.limit)} 대비`);
    setText(x.actLine, r.activity ? `현재: ${r.activity}` : "");
    x.actLine.hidden = !r.activity;
    setText(x.note, r.note);
    x.note.hidden = !r.note;

    const items = r.id === "main" ? [] : r.items;   // 메인의 세션·도구는 위 칸과 상단 게이지에 이미 있다
    const key = JSON.stringify(items.map((i) => [i.kind, i.id, i.state, i.working, i.tokens, i.model, i.effort, Math.floor((i.age || 0) / 5), Math.floor((i.dur || 0) / 5)]));
    if (key !== x.subKey) {
      x.subKey = key;
      x.sub.replaceChildren(...items.map((i) => itemNode(i, r.id)));
    }
  }
}

function renderOthers(list) {
  const p = $("others");
  p.hidden = !list.length;
  if (!list.length) return;
  setText(p, "방이 없는 에이전트도 일하는 중: " + list.map((a) => `${a.type} ${a.id} (${fmtTok(a.tokens)})`).join(", "));
}

// ------------------------------------------------------------ 이벤트·보고서

let eventsKey = "";
function renderEvents(list) {
  const key = JSON.stringify(list);
  $("eventsEmpty").hidden = list.length > 0;
  if (key === eventsKey) return;
  eventsKey = key;
  $("events").replaceChildren(...list.map((e) => {
    const li = el("li");
    li.dataset.kind = e.kind;
    const time = el("time", "ev-time", e.time ? e.time.slice(11) || e.time : "");
    if (e.time) time.title = e.time;
    const body = el("div", "ev-body");
    body.append(el("div", "ev-text", e.text));
    const meta = [e.session && "세션 " + e.session, e.tokens && /^\d+$/.test(e.tokens) ? fmtTok(+e.tokens) + " 토큰" : e.tokens, e.rest].filter(Boolean).join(" · ");
    if (meta) body.append(el("div", "ev-meta", meta));
    li.append(time, body);
    return li;
  }));
}

let reportsKey = "", selected = null, selectedMtime = null, loading = false;
function renderReports(list) {
  $("reportsEmpty").hidden = list.length > 0;
  // 목록 구성(이름·순서)이 바뀔 때만 다시 만든다. 시간·크기는 그 자리에서 글자만 바꿔 누르는 도중 버튼이 바뀌지 않게 한다
  const key = JSON.stringify(list.map((r) => r.name));
  if (key !== reportsKey) {
    reportsKey = key;
    $("reports").replaceChildren(...list.map((r) => {
      const li = el("li");
      const b = el("button", "rep");
      b.type = "button";
      b.dataset.name = r.name;
      b.append(el("span", "rep-name", r.name), el("span", "rep-meta"));
      b.addEventListener("click", () => openReport(r.name));
      li.append(b);
      return li;
    }));
  }
  const buttons = $("reports").querySelectorAll("button.rep");
  list.forEach((r, i) => buttons[i] && setText(buttons[i].lastChild, `${fmtAge(r.age)} · ${fmtSize(r.size)}`));
  for (const b of buttons) {
    const on = b.dataset.name === selected;
    b.classList.toggle("selected", on);
    setAttr(b, "aria-pressed", on ? "true" : "false");
  }
  const cur = list.find((r) => r.name === selected);
  if (cur && selectedMtime != null && cur.mtime !== selectedMtime && !loading) openReport(selected, true);
}

async function openReport(name, quiet) {
  selected = name;
  loading = true;
  if (!quiet) setText($("previewHead"), name + " 읽는 중…");
  try {
    const r = await fetch("/api/report?name=" + encodeURIComponent(name), { cache: "no-store" });
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || r.status);
    if (selected !== name) return;
    selectedMtime = d.mtime;
    setText($("previewHead"), `${d.name} · ${fmtSize(d.size)}${quiet ? " · 방금 바뀜" : ""}`);
    $("preview").textContent = d.text + (d.truncated ? "\n\n… (앞 512KB만 보여 줍니다)" : "");
    if (!quiet) $("preview").scrollTop = 0;
  } catch (e) {
    selectedMtime = null;
    setText($("previewHead"), `${name}: 읽지 못했습니다 (${e.message})`);
    $("preview").textContent = "";
  } finally {
    loading = false;
  }
  for (const b of $("reports").querySelectorAll("button.rep")) b.classList.toggle("selected", b.dataset.name === selected);
}

// ------------------------------------------------------------ 불러오기

let handoffKey = "";
function renderHandoff(h) {
  const pending = (h && h.pending) || [], next = (h && h.next) || [];
  const key = JSON.stringify([pending, next]);
  if (key === handoffKey) return;
  handoffKey = key;
  $("handoffPanel").classList.toggle("has-pending", pending.length > 0);
  $("pendingEmpty").hidden = pending.length > 0;
  $("pendingList").replaceChildren(...pending.map((t) => el("li", null, t)));
  $("nextEmpty").hidden = next.length > 0;
  $("nextList").replaceChildren(...next.map((t) => el("li", null, t)));
}

function render(s) {
  renderTop(s);
  renderGates(s.gates, s.status.word);
  renderBoard(s.rooms);
  renderOthers(s.others);
  renderHandoff(s.handoff);
  renderEvents(s.events);
  renderReports(s.reports);
  setText($("updated"), "갱신 " + new Date(s.now * 1000).toLocaleTimeString("ko-KR", { hour12: false }));
  setText($("rootName"), (s.demo ? "데모 임시 폴더 " : "프로젝트 ") + s.root);
}

let failures = 0;
async function poll() {
  try {
    const r = await fetch("/api/state", { cache: "no-store" });
    if (!r.ok) throw new Error(String(r.status));
    render(await r.json());
    failures = 0;
  } catch (e) {
    failures += 1;
  }
  const lost = failures >= 2;   // 한 번 놓친 것은 넘어간다
  $("conn").hidden = !lost;
  document.body.classList.toggle("stale", lost);
  setTimeout(poll, POLL_MS);
}
poll();

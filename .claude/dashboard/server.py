#!/usr/bin/env python3
"""하네스 실시간 대시보드(Agent Office). 표준 라이브러리만 쓴다.

실행:  python3 .claude/dashboard/server.py [포트(기본 8765)] [--demo] [--root 프로젝트_폴더]
접속:  http://localhost:8765

- 읽기 전용이다. 하네스 파일을 하나도 고치지 않는다. --demo는 임시 폴더에만 쓰고 끝날 때 지운다.
- 127.0.0.1에만 연다. Host 머리글이 localhost·127.0.0.1이 아니면 거절한다(DNS 리바인딩 막기).
- .env 계열과 사용자지시.md는 열지 않는다. 모든 파일 읽기가 Reader.path() 한 곳을 지나고, 거기서 막는다.
- 판정은 하네스와 같게 한다.
  설계 확인: protect.py처럼 마지막 기록이 '승인'이고 지문이 지금 설계_요약.md와 같아야 통과.
  검토 작업: done이 없고 pid가 살아 있으면 WORKING. pid가 죽었으면 claude-review.py처럼 결과 없이 멈춘 것으로 본다.
  에이전트·메인: 마지막 기록(at)이 60초 안이면 WORKING.
- --demo: 임시 폴더에 하네스와 같은 형식으로 가짜 상태 파일을 쓰고 1.2초마다 바꾼다. 화면은 실제와 같은 읽기 코드로 그린다.
"""
import argparse
import atexit
import hashlib
import json
import os
import random
import re
import shutil
import signal
import sys
import tempfile
import threading
import time
import unicodedata
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

HERE = os.path.dirname(os.path.realpath(__file__))
ACTIVE_SEC = 60            # 이 시간 안에 기록이 갱신됐으면 WORKING
AGENT_ACTIVE_SEC = 300     # 에이전트 기록은 도구를 쓸 때만 갱신된다. 긴 글을 쓰는 동안 몇 분 조용해도 WORKING으로 둔다
MAX_REPORT = 512 * 1024    # 보고서 미리보기는 앞 512KB까지
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
GATES = (("관문 ⓪", "문제 확정"), ("설계 확인", "설계 승인"), ("관문 ①", "뼈대·핵심 기능"),
         ("관문 ②", "구현 검토"), ("관문 ③", "제출"))
LITE_SKIP = ("관문 ⓪", "설계 확인")   # profile lite는 이 둘의 쓰기 잠금을 생략한다(CLAUDE.md 3절)
NAMES = ("관문 ⓪", "설계 확인", "관문 ①", "관문 ②", "관문 ③", "성공 기준")
ROOMS = (  # (id, 이름, 하는 일, 이 방에 앉는 에이전트 type)
    ("main", "Main", "메인 세션 · 판단·위임·소통", ()),
    ("research-doc", "research-doc", "문서·조사", ("research-doc",)),
    ("backend-dev", "backend-dev", "백엔드 구현", ("backend-dev",)),
    ("frontend-dev", "frontend-dev", "화면 구현", ("frontend-dev",)),
    ("qa", "qa", "시험·검수", ("qa",)),
    ("review", "Review", "triage · 독립 검토", ("triage",)),
    ("general", "General", "일반 에이전트 · 방이 없는 type 모두", ("*",)),   # "*" = 다른 방에 없는 type
)
ROOM_OF = {t: rid for rid, _, _, types in ROOMS for t in types if t != "*"}
CATCH_ALL = any("*" in types for *_, types in ROOMS)
SAFE_NAME = re.compile(r"[A-Za-z0-9_-]+")
JOB_NAME = re.compile(r"[0-9]{8}-[0-9]{6}_[0-9]+")


def nfc(s):
    return unicodedata.normalize("NFC", s)


def forbidden(path):
    """대시보드가 절대 열지 않는 파일: .env 계열 전부와 사용자지시.md."""
    name = nfc(os.path.basename(path))
    return name == ".env" or name.startswith(".env.") or name == "사용자지시.md"


def as_int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def iso_ts(s):
    """context-guard.py가 적는 시각 형식(%Y-%m-%dT%H:%M:%S%z)."""
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except (TypeError, ValueError):
        return None


def local_ts(s, fmt="%Y-%m-%d %H:%M:%S"):
    try:
        return time.mktime(time.strptime(s, fmt))
    except (TypeError, ValueError, OverflowError):
        return None


def age_of(now, ts):
    return None if ts is None else max(0.0, now - ts)


class Reader:
    """프로젝트 폴더 안의 파일만 읽는다. 금지 파일과 폴더 밖(심볼릭 링크 포함)은 None."""

    def __init__(self, root):
        self.root = os.path.realpath(root)
        self._cache = {}
        self._lock = threading.Lock()

    def path(self, rel):
        if "\x00" in rel or forbidden(rel):
            return None
        p = os.path.realpath(os.path.join(self.root, rel))
        if p != self.root and not p.startswith(self.root + os.sep):
            return None
        return None if forbidden(p) else p

    def read(self, rel, limit=None, tail=None):
        p = self.path(rel)
        if p is None:
            return None
        try:
            with open(p, "rb") as f:
                if tail:
                    size = f.seek(0, os.SEEK_END)
                    f.seek(max(0, size - tail))
                    data = f.read()
                    return data.split(b"\n", 1)[-1] if size > tail else data   # 잘린 첫 줄은 버린다
                return f.read(limit) if limit else f.read()
        except OSError:
            return None

    def text(self, rel, **kw):
        b = self.read(rel, **kw)
        return None if b is None else b.decode("utf-8", "replace")

    def json(self, rel):
        """바뀌지 않은 파일은 다시 읽지 않는다. 훅이 쓰는 중이라 깨져 있으면 마지막으로 읽은 값을 쓴다."""
        p = self.path(rel)
        try:
            st = os.stat(p) if p else None
        except OSError:
            st = None
        if st is None:
            return None
        key = (st.st_mtime_ns, st.st_size)
        with self._lock:
            hit = self._cache.get(rel)
        if hit and hit[0] == key:
            return hit[1]
        b = self.read(rel, limit=1 << 20)
        try:
            v = json.loads(b.decode("utf-8")) if b is not None else None
        except ValueError:
            return hit[1] if hit else None
        with self._lock:
            self._cache[rel] = (key, v)
        return v

    def listdir(self, rel):
        p = self.path(rel)
        try:
            return sorted(os.listdir(p)) if p and os.path.isdir(p) else []
        except OSError:
            return []

    def mtime(self, rel):
        p = self.path(rel)
        try:
            return os.stat(p).st_mtime if p else None
        except OSError:
            return None


# ---------------------------------------------------------------- 읽어서 모으기

def thresholds(rd):
    t = {"gate": 300000, "soft": 400000, "hard": 480000, "agent": 200000}
    keys = {"CTX_GATE_TOKENS": "gate", "CTX_SOFT_TOKENS": "soft", "CTX_TOKENS": "hard", "CTX_AGENT_TOKENS": "agent"}
    for line in (rd.text(".claude/hooks/ctx.conf", limit=65536) or "").splitlines():
        m = re.match(r"^(CTX_[A-Z_]+)=([1-9][0-9]*)\s*$", line)
        if m and m.group(1) in keys:
            t[keys[m.group(1)]] = int(m.group(2))
    st = rd.json(".claude/settings.json")
    win = as_int(st.get("autoCompactWindow")) if isinstance(st, dict) else None
    t["scale"] = max(win or 600000, int(t["hard"] * 1.1))
    return t


def canon(s):
    """record-user.py·protect.py와 같은 이름 맞추기('관문 0' → '관문 ⓪')."""
    k = re.sub(r"관문([0-3])", lambda m: "관문" + "⓪①②③"[int(m.group(1))], re.sub(r"\s+", "", nfc(s)))
    return {x.replace(" ", ""): x for x in NAMES}.get(k, nfc(s).strip())


def approvals(rd):
    """승인기록.md의 줄: - 시각 | 이름 | 승인·취소·보류 | 설계_요약.md 지문 | 세션. 이름마다 마지막 줄이 이긴다."""
    out = {}
    for x in (rd.text(".claude/handoff/승인기록.md") or "").splitlines():
        c = [y.strip() for y in x.lstrip("- ").split("|")]
        if x.startswith("- ") and len(c) >= 4:
            out[canon(c[1])] = {"at": c[0], "kind": c[2], "hash": c[3]}
    return out


def gates(rd, profile):
    ap = approvals(rd)
    summary = rd.read("설계_요약.md")
    h = hashlib.sha256(summary).hexdigest()[:16] if summary is not None else "없음"
    out = []
    for name, label in GATES:
        a = ap.get(name)
        if name == "관문 ⓪" and not (a and a["kind"] == "승인") and ap.get("문제 확정", {}).get("kind") == "승인":
            a = ap["문제 확정"]   # protect.py는 '문제 확정 승인'도 관문 ⓪으로 본다
        state, note = "pending", ""
        if a:
            if a["kind"] == "승인":
                if name == "설계 확인" and a["hash"] != h:
                    state, note = "stale", "승인 뒤 설계_요약.md가 바뀜"
                else:
                    state = "passed"
            elif a["kind"] == "취소":
                state, note = "cancelled", "요구가 바뀌어 취소됨"
            else:
                state, note = "held", a["kind"]
        if state == "pending" and profile == "lite" and name in LITE_SKIP:
            state, note = "skipped", "lite 프로필은 생략"
        out.append({"name": name, "label": label, "state": state, "at": a["at"] if a else None, "note": note, "current": False})
    for g in out:
        if g["state"] not in ("passed", "skipped"):
            g["current"] = True
            break
    return out


def short_model(m):
    """긴 모델 ID를 대시보드용 짧은 이름으로 정리한다."""
    s = str(m or "").strip()
    if not s:
        return ""
    low = s.lower()
    if "opus" in low:
        ver = re.search(r"opus[-_ ]?(\d+(?:[.-]\d+)?)", low)
        return "Opus" + (f" {ver.group(1).replace('-', '.')}" if ver else "")
    if "sonnet" in low:
        ver = re.search(r"sonnet[-_ ]?(\d+(?:[.-]\d+)?)", low)
        return "Sonnet" + (f" {ver.group(1).replace('-', '.')}" if ver else "")
    if "haiku" in low:
        ver = re.search(r"haiku[-_ ]?(\d+(?:[.-]\d+)?)", low)
        return "Haiku" + (f" {ver.group(1).replace('-', '.')}" if ver else "")
    if "neon" in low:
        return "Neon"
    if "sol" in low or "codex" in low:
        return "Codex"
    return s[:22]


def norm_effort(e, model=""):
    s = str(e or "").strip().lower()
    if s in ("low", "medium", "high", "max"):
        return s
    # 모델 이름 끝에 -high / -medium / -low가 붙은 경우(예: gemini-4-neon-high)
    m = re.search(r"[-_](low|medium|high|max)$", str(model or "").strip().lower())
    return m.group(1) if m else ""


def main_ctx(rd, now, th):
    C = ".claude/state/ctx"
    sid = (rd.text(f"{C}/current-session", limit=256) or "").strip()
    note = ""
    if not SAFE_NAME.fullmatch(sid):
        cands = [n[:-5] for n in rd.listdir(C) if n.endswith(".json") and SAFE_NAME.fullmatch(n[:-5])]
        sid = max(cands, key=lambda s: rd.mtime(f"{C}/{s}.json") or 0, default="")
        note = "current-session이 없어 가장 최근 세션을 보여 줌" if sid else "세션 기록 없음"
    d = rd.json(f"{C}/{sid}.json") if sid else None
    d = d if isinstance(d, dict) else {}
    at = iso_ts(d.get("at")) or (rd.mtime(f"{C}/{sid}.json") if d else None)
    tool = ""
    for line in reversed((rd.text(f"{C}/{sid}.jsonl", tail=4096) or "").splitlines() if sid else []):
        try:
            tool = str(json.loads(line).get("tool") or "")
            break
        except (ValueError, AttributeError):
            continue
    age = age_of(now, at)
    raw_model = str(d.get("model") or "")
    return {"session": sid[:8], "tokens": as_int(d.get("tokens")), "age": age, "tool": tool,
            "model": short_model(raw_model), "model_raw": raw_model, "effort": norm_effort(d.get("effort"), raw_model),
            "working": age is not None and age <= ACTIVE_SEC, "note": note}


def agents(rd, now):
    A = ".claude/state/ctx/agents"
    out = []
    for n in rd.listdir(A):
        if not (n.endswith(".json") and SAFE_NAME.fullmatch(n[:-5])):
            continue
        d = rd.json(f"{A}/{n}")
        if not isinstance(d, dict):
            continue
        age = age_of(now, iso_ts(d.get("at")) or rd.mtime(f"{A}/{n}"))
        raw_model = str(d.get("model") or "")
        tool = str(d.get("tool") or "").strip()
        target = str(d.get("target") or "").strip()
        if target.startswith(".env"):
            target = ""
        activity = f"{tool} · {target}" if (tool and target) else tool
        out.append({"id": str(d.get("agent") or n[:-5])[:8], "type": str(d.get("type") or "?"),
                    "tokens": as_int(d.get("tokens")), "age": age, "working": age is not None and age <= AGENT_ACTIVE_SEC,
                    "model": short_model(raw_model), "model_raw": raw_model, "effort": norm_effort(d.get("effort"), raw_model),
                    "activity": activity})
    out.sort(key=lambda a: a["age"] if a["age"] is not None else 1e18)
    return out


def handoff_summary(rd):
    """인계.md에서 2절(다음에 할 첫 행동)과 5절(사용자 결정 대기)만 안전하게 뽑는다."""
    raw = rd.text(".claude/handoff/인계.md", limit=64 * 1024)
    if not raw:
        return {"next": [], "pending": []}
    cleaned = re.sub(r"<!--.*?-->", "", nfc(raw), flags=re.S)
    cur, sec2, sec5 = "", [], []
    for ln in cleaned.splitlines():
        m = re.match(r"^##\s+(\d+)\.", ln)
        if m:
            cur = m.group(1)
            continue
        s = ln.strip()
        if not s or s == "없음":
            continue
        if cur == "2":
            sec2.append(s.lstrip("-* ").strip())
        elif cur == "5":
            sec5.append(s.lstrip("-* ").strip())
    return {"next": sec2[:5], "pending": sec5[:8]}


def pid_alive(s):
    if not s.isdigit() or int(s) <= 1:
        return False
    try:
        os.kill(int(s), 0)   # 신호 0: 살아 있는지만 본다
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def review_jobs(rd, now):
    J = ".claude/state/review-jobs"
    jobs = []
    for n in [x for x in rd.listdir(J) if JOB_NAME.fullmatch(x)][-30:]:
        rel = f"{J}/{n}"
        started = local_ts(n[:15], "%Y%m%d-%H%M%S") or rd.mtime(rel)
        lens = (rd.text(f"{rel}/lens", limit=200) or "").strip() or "일반"
        done = rd.text(f"{rel}/done", limit=4096)
        if done is not None:
            state = "ok" if done.split("\n", 1)[0].strip() == "ok" else "failed"
            end = rd.mtime(f"{rel}/done")
        else:
            pid = (rd.text(f"{rel}/pid", limit=32) or "").strip()
            fresh = started is not None and now - started < 30   # 막 만든 작업은 pid가 아직 없을 수 있다
            state = "running" if pid_alive(pid) or (not pid and fresh) else "stopped"
            end = None
        raw_model = (rd.text(f"{rel}/model", limit=120) or "").strip()
        if not raw_model and done:
            lines_ = done.splitlines()
            if len(lines_) > 1:
                m_ = re.search(r"_(?:문서|구현|재확인|인계|일반)_([^_]+)_\d{8}-\d{6}", lines_[1])
                if m_:
                    raw_model = m_.group(1)
        jobs.append({"id": n, "lens": lens, "state": state, "age": age_of(now, started),
                     "model": short_model(raw_model), "model_raw": raw_model, "effort": norm_effort("", raw_model),
                     "since": 0.0 if state == "running" else age_of(now, end or rd.mtime(rel)),   # 마지막 활동: 도는 중이면 지금, 끝났으면 끝난 때
                     "dur": None if started is None else max(0.0, (end or now) - started)})
    jobs.sort(key=lambda j: (j["state"] != "running", j["age"] if j["age"] is not None else 1e18))
    return jobs


def event_kind(text):
    if "안전망" in text or text.startswith("요약("):   # 요약(...) = 자동 압축이 일어남
        return "bad"
    if "교대" in text or text.startswith("세션 종료"):
        return "swap"
    if "기준" in text or "알림" in text:
        return "warn"
    return "info"


def events(rd):
    """ctx-events.log: 시각 | 세션 | 토큰 | 사건 | 변경 n개 (뒤쪽 칸은 없을 수 있다)."""
    raw = rd.text(".claude/state/logs/ctx-events.log", tail=64 * 1024) or ""
    out = []
    for x in reversed([y for y in raw.splitlines() if y.strip()][-20:]):
        p = [y.strip() for y in x.split(" | ")]
        if len(p) < 4:
            out.append({"time": "", "session": "", "tokens": "", "text": x.strip(), "rest": "", "kind": "info"})
        else:
            out.append({"time": p[0], "session": p[1], "tokens": p[2], "text": p[3], "rest": " | ".join(p[4:]), "kind": event_kind(p[3])})
    return out


REPORTS = ".claude/state/reports"


def report_path(rd, n):
    """보고서 폴더 바로 아래의 .md 파일. 폴더 밖을 가리키는 심볼릭 링크는 None(목록과 열기가 같이 쓴다)."""
    if not n.endswith(".md") or n.startswith("."):
        return None
    base, p = rd.path(REPORTS), rd.path(f"{REPORTS}/{n}")
    return p if base and p and os.path.isfile(p) and os.path.dirname(p) == base else None


def reports(rd, now):
    items = []
    for n in rd.listdir(REPORTS):
        p = report_path(rd, n)
        try:
            st = os.stat(p) if p else None
        except OSError:
            st = None
        if st:
            items.append({"name": nfc(n), "mtime": st.st_mtime, "age": age_of(now, st.st_mtime), "size": st.st_size})
    items.sort(key=lambda r: -r["mtime"])
    return items[:10]


def report(rd, name):
    """보고서 폴더 바로 아래의 .md 한 개만. 다른 곳을 가리키는 심볼릭 링크는 거절한다."""
    name = nfc(name or "")
    if not name.endswith(".md") or name.startswith(".") or any(c in name for c in "/\\\x00"):
        return None
    actual = next((n for n in rd.listdir(REPORTS) if nfc(n) == name), None)
    p = report_path(rd, actual) if actual else None
    if p is None:
        return None
    b = rd.read(f"{REPORTS}/{actual}", limit=MAX_REPORT + 1)
    if b is None:
        return None
    st = os.stat(p)
    return {"name": name, "mtime": st.st_mtime, "size": st.st_size, "truncated": len(b) > MAX_REPORT,
            "text": b[:MAX_REPORT].decode("utf-8", "replace")}


def status_word(first):
    """run.py·chat.py와 같게 읽는다: 첫 줄에서 ` 와 * 를 지우고 첫 낱말(`CONTINUE`, **GATE** 도 알아본다)."""
    return (re.sub(r"[`*]", "", first).split() or [""])[0]


def collect(rd, demo):
    now = time.time()
    hc = rd.json(".claude/harness.json")
    hc = hc if isinstance(hc, dict) else {}
    name, stack = str(hc.get("project") or ""), str(hc.get("stack") or "")
    profile = hc.get("profile") if hc.get("profile") in ("full", "lite") else "full"
    screen = hc.get("screen") is not False
    status = (rd.text(".claude/state/status", limit=4096) or "").splitlines()
    th = thresholds(rd)
    ctx = main_ctx(rd, now, th)
    ags = agents(rd, now)
    jobs = review_jobs(rd, now)

    rooms = []
    for rid, title, role, types in ROOMS:
        r = {"id": rid, "title": title, "role": role, "disabled": False, "note": "", "items": [], "model": "", "effort": "", "activity": ""}
        if rid == "main":
            r.update(working=ctx["working"], tokens=ctx["tokens"], limit=th["hard"], age=ctx["age"], count=int(ctx["working"]),
                     model=ctx["model"], effort=ctx["effort"], activity=f"도구 · {ctx['tool']}" if ctx["tool"] else "",
                     note=ctx["note"], items=[{"kind": "session", "label": ctx["session"] or "—", "tool": ctx["tool"]}])
        else:
            mine = [a for a in ags if a["type"] in types or ("*" in types and a["type"] not in ROOM_OF)]
            on = [a for a in mine if a["working"]]
            last = mine[0] if mine else None
            r.update(working=bool(on), tokens=last["tokens"] if last else None, limit=th["agent"],
                     age=last["age"] if last else None, count=len(on),
                     model=last["model"] if last else "", effort=last["effort"] if last else "",
                     activity=last["activity"] if last else "",
                     items=[dict(a, kind="agent") for a in (on[:3] or mine[:1])])
            if rid == "frontend-dev" and not screen:
                r.update(disabled=True, note="화면 없는 프로젝트(screen: false)")
            if rid == "review":
                running = [j for j in jobs if j["state"] == "running"]
                r["working"] = r["working"] or bool(running)
                r["jobs_running"] = len(running)
                r["items"] = r["items"] + [dict(j, kind="job") for j in jobs[:4]]
                lead_job = running[0] if running else (jobs[0] if jobs else None)
                if lead_job and lead_job.get("model"):
                    r["model"] = lead_job["model"]
                    r["effort"] = lead_job.get("effort", "")
                if running:
                    r["activity"] = f"{running[0]['lens']} 독립 검토 진행 중"
                since = [j["since"] for j in jobs if j["since"] is not None]
                if since and (r["age"] is None or min(since) < r["age"]):
                    r["age"] = min(since)
        rooms.append(r)

    others = [] if CATCH_ALL else [a for a in ags if a["type"] not in ROOM_OF and a["working"]]
    return {
        "now": now, "demo": demo, "root": os.path.basename(rd.root),
        "project": {"name": name, "unset": not name or "[채움]" in name, "profile": profile,
                    "stack": stack, "stack_unset": not stack or "[채움]" in stack},
        "status": {"word": status_word(status[0] if status else ""), "reason": status[1].strip() if len(status) > 1 else ""},
        "gates": gates(rd, profile),
        "ctx": dict(ctx, thresholds=th),
        "rooms": rooms,
        "others": others,
        "handoff": handoff_summary(rd),
        "events": events(rd),
        "reports": reports(rd, now),
    }


# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = "HarnessDashboard"
    sys_version = ""

    def log_message(self, fmt, *args):   # 요청마다 찍지 않는다
        pass

    def send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; "
                         "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, code, obj):
        self.send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):
        if (self.headers.get("Host") or "").lower() not in self.server.allowed_hosts:
            return self.send_json(403, {"error": "localhost로만 접속할 수 있습니다"})
        u = urlsplit(self.path)
        try:
            if u.path == "/api/state":
                return self.send_json(200, collect(self.server.reader, self.server.demo))
            if u.path == "/api/report":
                r = report(self.server.reader, parse_qs(u.query).get("name", [""])[0])
                return self.send_json(200, r) if r else self.send_json(404, {"error": "보고서를 찾지 못했습니다"})
        except Exception as e:   # 읽다 실패해도 서버는 계속 돈다
            return self.send_json(500, {"error": f"{type(e).__name__}: {e}"})
        if u.path in STATIC:
            fname, ctype = STATIC[u.path]
            try:
                with open(os.path.join(HERE, fname), "rb") as f:
                    return self.send(200, f.read(), ctype)
            except OSError:
                pass
        return self.send_json(404, {"error": "없는 주소"})

    do_HEAD = do_GET


# ---------------------------------------------------------------- 데모

def _report_body(name, sid):
    verdict = "FAIL" if "실패" in name else "PASS"
    return (f"# {name[:-3]}\n\n"
            f"한 줄 판정: {verdict} — 데모 보고서 — 결정 1건 · 질문 0건 — .claude/state/reports/{name}\n\n"
            "## 한 일\n\n"
            "- 맡은 범위의 파일을 읽고 결과를 표로 정리했다.\n"
            "- 시험 명령과 결과를 아래에 그대로 남겼다.\n\n"
            "| 항목 | 결과 | 근거 |\n|---|---|---|\n"
            f"| 목록 API | {'실패' if verdict == 'FAIL' else '통과'} | `tests/test_api.py` |\n"
            "| 권한 처리 | 통과 | `app/auth.py:42` |\n\n"
            "## 남은 일\n\n" + ("- 로그인 시험이 두 번 연달아 실패했다. 원인 후보 2개를 적었다.\n" if verdict == "FAIL" else "- 없음\n") +
            f"\n(데모 모드가 만든 가짜 보고서입니다. 세션 {sid[:8]})\n")


DEMO_SCENARIO = (   # t: 틱 수(1틱 1.2초), st: status 두 줄, work: 일하는 에이전트, do: 시작할 때 할 일, full: full 프로필만
    dict(t=6, st=("CONTINUE", "요구사항 분석: 고객 원문 3개를 research-doc에 맡김"), work=("research-doc",)),
    dict(t=5, st=("GATE", "관문 ⓪: 문제 정의와 질문 목록 확인 대기"), do=(("report", "관문0_요약팩.md"),), full=True),
    dict(t=6, st=("CONTINUE", "설계 문서 작성: 설계.md·설계_요약.md"), work=("research-doc",), do=(("approve", "관문 ⓪"),)),
    dict(t=6, st=("CONTINUE", "설계 문서 독립 검토(문서)"), do=(("review", "문서"),)),
    dict(t=5, st=("CONTINUE", "검토 지적 1차 사실확인"), work=("triage",), do=(("review_done",), ("report", "문서검토_사실확인.md"))),
    dict(t=5, st=("GATE", "설계 확인: 설계_요약.md 확인 대기"), full=True),
    dict(t=8, st=("CONTINUE", "0·1단계: API 6개와 목록 화면"), work=("backend-dev", "frontend-dev"), do=(("approve", "설계 확인"),)),
    dict(t=5, st=("CONTINUE", "1단계 시험"), work=("qa",), do=(("report", "qa_1단계.md"),)),
    dict(t=5, st=("GATE", "관문 ①: 뼈대·핵심 기능 확인 대기"), do=(("report", "관문1_요약팩.md"),)),
    dict(t=2, st=("CONTINUE", "관문 ① 승인: 다음 단계 준비"), do=(("approve", "관문 ①"),)),
    dict(t=5, st=("GATE", "요구 변경: 바뀐 설계_요약.md 재승인 대기"), do=(("summary_change",),), full=True),
    dict(t=10, st=("CONTINUE", "나머지 구현: 통계 화면과 권한 처리"), work=("backend-dev", "frontend-dev"),
         do=(("approve", "설계 확인"), ("main_tokens", 384000), ("agent_tokens", "backend-dev", 186000))),
    dict(t=4, st=("CONTINUE", "인계 커밋 뒤 새 세션으로 교대"), do=(("swap",),)),
    dict(t=6, st=("CONTINUE", "구현 독립 검토"), do=(("review", "구현"),)),
    dict(t=5, st=("CONTINUE", "검토 지적 1차 사실확인"), work=("triage",), do=(("review_done",), ("report", "구현검토_사실확인.md"))),
    dict(t=5, st=("BLOCKED", "수정 2회 연속 실패: 로그인 시험. 원인과 시도한 방법은 보고서에 적음"), do=(("report", "qa_로그인_실패.md"),)),
    dict(t=6, st=("CONTINUE", "로그인 시험 원인 수정 뒤 다시 시험"), work=("backend-dev", "qa")),
    dict(t=4, st=("GATE", "관문 ②: 구현 검토 결과 확인 대기"), do=(("report", "관문2_요약팩.md"),)),
    dict(t=6, st=("CONTINUE", "제출 준비: 관문3_제출대조.md"), work=("research-doc", "qa"), do=(("approve", "관문 ②"),)),
    dict(t=4, st=("GATE", "관문 ③: 제출 대조표 확인 대기"), do=(("report", "관문3_제출대조.md"),)),
    dict(t=6, st=("DONE", "제출 ZIP을 만들었습니다. 업로드는 사용자가 합니다"), do=(("approve", "관문 ③"),)),
)


class Demo(threading.Thread):
    """임시 폴더에 하네스와 같은 형식의 상태 파일을 쓴다. 짝수 바퀴는 full, 홀수 바퀴는 lite 프로필."""
    TICK = 1.2

    def __init__(self, root):
        super().__init__(daemon=True)
        self.root, self.stop, self.loop = root, threading.Event(), 0

    def p(self, rel):
        return os.path.join(self.root, rel)

    def put(self, rel, text):
        p = self.p(rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(p + ".tmp", p)

    def add(self, rel, line):
        os.makedirs(os.path.dirname(self.p(rel)), exist_ok=True)
        with open(self.p(rel), "a", encoding="utf-8") as f:
            f.write(line + "\n")

    @staticmethod
    def iso(back=0):
        return datetime.fromtimestamp(time.time() - back).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")

    def event(self, text, tokens=None):
        self.add(".claude/state/logs/ctx-events.log",
                 f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {self.sid[:8]} | {self.main if tokens is None else tokens} | {text} | 변경 {self.dirty}개")

    DEMO_SPEC = {
        "research-doc": ("claude-sonnet-4-6", "medium", [("Read", "원문_요구사항.md"), ("Write", "요구사항.md")]),
        "backend-dev": ("claude-opus-4-6", "high", [("Edit", "orders.py"), ("Bash", "pytest"), ("Edit", "schemas.py")]),
        "frontend-dev": ("claude-sonnet-4-6", "medium", [("Edit", "OrderTable.tsx"), ("Bash", "vitest"), ("Edit", "FilterBar.tsx")]),
        "qa": ("claude-sonnet-4-6", "medium", [("Bash", "pytest"), ("Bash", "playwright"), ("Write", "1단계_qa.md")]),
        "triage": ("claude-sonnet-4-6", "low", [("Read", "orders.py"), ("Grep", "status_code"), ("Write", "관문2_triage.md")]),
    }

    def write_main(self, back=0, tool=None):
        C = ".claude/state/ctx"
        self.put(f"{C}/{self.sid}.json", json.dumps({
            "session_id": self.sid, "tokens": self.main, "at": self.iso(back),
            "model": "claude-opus-4-6", "effort": "high"}))
        if tool:
            self.add(f"{C}/{self.sid}.jsonl", json.dumps({"at": self.iso(), "tokens": self.main, "tool": tool, "commit": 0}))

    def write_agent(self, typ, back=0):
        aid, tok = self.agents[typ]
        model, effort, acts = self.DEMO_SPEC.get(typ, ("claude-sonnet-4-6", "medium", [("Read", "README.md")]))
        tool, target = random.choice(acts)
        self.put(f".claude/state/ctx/agents/{aid}.json",
                 json.dumps({"agent": aid, "type": typ, "session": self.sid, "tokens": tok,
                             "model": model, "effort": effort, "tool": tool, "target": target, "at": self.iso(back)}))

    def summary_hash(self):
        with open(self.p("설계_요약.md"), "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:16]

    def reset(self):
        shutil.rmtree(self.p(".claude"), ignore_errors=True)
        self.lite = self.loop % 2 == 1
        self.put(".claude/harness.json", json.dumps({
            "project": "데모: 주문 관리 웹앱", "profile": "lite" if self.lite else "full",
            "stack": "FastAPI 0.115 · React 19 · MariaDB 11", "screen": True}, ensure_ascii=False, indent=2))
        self.put(".claude/hooks/ctx.conf", "CTX_SOFT_TOKENS=400000\nCTX_STEP_TOKENS=50000\nCTX_TOKENS=480000\n"
                                           "CTX_AGENT_TOKENS=200000\nCTX_GATE_TOKENS=300000\n")
        self.put(".claude/settings.json", '{"autoCompactWindow": 600000}\n')
        self.put("설계_요약.md", "# 설계 요약 v1\n\n- 주문 목록·상세·통계\n")
        for d in ("reports", "review-jobs", "logs", "ctx/agents"):
            os.makedirs(self.p(f".claude/state/{d}"), exist_ok=True)
        self.sid, self.main, self.dirty = str(uuid.uuid4()), 42000, 0
        self.agents, self.active, self.preset, self.job, self.warned = {}, set(), set(), None, set()
        self.put(".claude/state/ctx/current-session", self.sid + "\n")
        self.write_main(tool="Read")

    def act(self, a):
        k = a[0]
        if k == "approve":
            if self.lite and a[1] in LITE_SKIP:
                return
            p = self.p(".claude/handoff/승인기록.md")
            if not os.path.exists(p):
                self.add(".claude/handoff/승인기록.md", "# 승인 기록\n\n데모 모드가 쓴 가짜 승인 기록입니다. (시각 | 이름 | 승인·취소 | 설계_요약.md 지문 | 세션)\n")
            self.add(".claude/handoff/승인기록.md",
                     f"- {time.strftime('%Y-%m-%d %H:%M:%S')} | {a[1]} | 승인 | {self.summary_hash()} | {self.sid[:8]}")
        elif k == "report":
            self.put(f".claude/state/reports/{a[1]}", _report_body(a[1], self.sid))
        elif k == "review":
            self.job = f"{time.strftime('%Y%m%d-%H%M%S')}_{os.getpid()}"
            J = f".claude/state/review-jobs/{self.job}"
            self.put(f"{J}/lens", a[1] + "\n")
            self.put(f"{J}/model", ("gemini-4-neon-high" if a[1] == "문서" else "claude-opus-4-6") + "\n")
            self.put(f"{J}/pid", f"{os.getpid()}\n")   # 이 서버의 pid라 살아 있는 것으로 보인다
        elif k == "review_done" and self.job:
            self.put(f".claude/state/review-jobs/{self.job}/done", f"ok\n.claude/reviews/{self.job}_결과.md\n")
            self.job = None
        elif k == "summary_change":
            self.put("설계_요약.md", "# 설계 요약 v2\n\n- 주문 목록·상세·통계\n- 관리자 권한 추가\n")
        elif k == "main_tokens":
            self.main = a[1]
        elif k == "agent_tokens":
            self.agents[a[1]] = (uuid.uuid4().hex[:17], a[2])
            self.preset.add(a[1])
        elif k == "swap":
            self.event("커밋 뒤 교대 알림(기준 400000)")
            self.dirty = 0
            self.event("세션 종료(run.py, status=CONTINUE)")
            self.write_main(back=ACTIVE_SEC + 1)
            self.sid, self.main = str(uuid.uuid4()), 38000
            self.put(".claude/state/ctx/current-session", self.sid + "\n")
            self.write_main(tool="Read")

    def begin(self, s):
        self.put(".claude/state/status", f"{s['st'][0]}\n{s['st'][1]}\n")
        pending = f"- {s['st'][1]} 확인 및 승인 필요" if s["st"][0] in ("GATE", "BLOCKED") else "없음"
        self.put(".claude/handoff/인계.md",
                 f"# 인계\n\n## 2. 다음에 할 첫 행동\n- {s['st'][1]}\n\n## 5. 사용자 결정 대기\n{pending}\n")
        for a in s.get("do", ()):
            self.act(a)
        work = set(s.get("work", ()))
        for typ in self.active - work:   # 일을 마친 에이전트: 마지막 기록을 기준 시간보다 1초 더 전으로 돌려 바로 IDLE로 보이게
            self.write_agent(typ, back=AGENT_ACTIVE_SEC + 1)
        for typ in work - self.active:   # 새로 맡긴 일은 새 에이전트가 한다(agent_tokens로 정해 둔 것은 그대로)
            if typ not in self.preset:
                self.agents[typ] = (uuid.uuid4().hex[:17], random.randint(12000, 30000))
        self.active, self.preset = work, set()
        if s["st"][0] != "CONTINUE":
            self.write_main(back=ACTIVE_SEC + 1)   # 관문·멈춤·완료에서는 메인도 사용자를 기다린다

    def tick(self, s):
        for typ in self.active:
            aid, tok = self.agents[typ]
            tok += random.randint(1500, 7000)
            self.agents[typ] = (aid, tok)
            self.write_agent(typ)
            if tok >= 200000 and aid not in self.warned:
                self.warned.add(aid)
                self.event(f"에이전트 기준 넘음({typ} {aid[:8]}, 기준 200000)", tokens=tok)
        if s["st"][0] == "CONTINUE":
            before = self.main
            self.main += random.randint(1500, 5500)
            self.dirty = max(0, self.dirty + random.choice((-1, 0, 1, 1)))
            self.write_main(tool=random.choice(("Bash", "Read", "Edit", "Agent", "Grep")))
            if before < 400000 <= self.main:
                self.event("인계 먼저 고치기 알림(기준 400000)")

    def run(self):
        while not self.stop.is_set():
            try:
                self.reset()
                for s in DEMO_SCENARIO:
                    if self.lite and s.get("full"):
                        continue
                    self.begin(s)
                    for _ in range(s["t"]):
                        self.tick(s)
                        if self.stop.wait(self.TICK):
                            return
                self.loop += 1
            except OSError:
                if self.stop.wait(1):
                    return


# ---------------------------------------------------------------- 실행

def main():
    ap = argparse.ArgumentParser(description="하네스 실시간 대시보드(읽기 전용, 127.0.0.1에만 엶)")
    ap.add_argument("port", nargs="?", type=int, default=8765, help="포트(기본 8765)")
    ap.add_argument("--demo", action="store_true", help="임시 폴더에 가짜 상태를 만들고 몇 초마다 바꿔 보여 줌")
    ap.add_argument("--root", help="볼 프로젝트 폴더(기본: 이 파일 기준 두 단계 위)")
    a = ap.parse_args()
    if not 1 <= a.port <= 65535:
        ap.error("포트는 1~65535입니다")
    if a.demo and a.root:
        ap.error("--demo와 --root는 함께 쓰지 않습니다")

    if not a.demo:
        root = os.path.realpath(a.root or os.path.join(HERE, "..", ".."))
        if not os.path.isdir(os.path.join(root, ".claude")):
            sys.exit(f"하네스 프로젝트가 아닙니다(.claude 폴더 없음): {root}")

    try:   # 포트를 먼저 연다. 실패하면 데모 임시 폴더를 만들지 않고 끝낸다
        srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    except OSError as e:
        sys.exit(f"포트 {a.port}를 열지 못했습니다({e.strerror}). 이미 쓰는 중이면 다른 포트를 주세요: python3 {sys.argv[0]} 8766")

    demo = None
    if a.demo:
        root = tempfile.mkdtemp(prefix="harness-demo-")
        demo = Demo(root)

        def cleanup():
            demo.stop.set()
            try:
                if demo.is_alive():
                    demo.join(timeout=3)
            finally:
                shutil.rmtree(root, ignore_errors=True)
        atexit.register(cleanup)
    srv.daemon_threads = True
    srv.reader, srv.demo = Reader(root), bool(a.demo)
    srv.allowed_hosts = {f"{h}:{a.port}" for h in ("localhost", "127.0.0.1")} | ({"localhost", "127.0.0.1"} if a.port == 80 else set())
    if demo:
        demo.start()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    print(f"하네스 대시보드: http://localhost:{a.port}  (읽기 전용, 127.0.0.1에만 열림{', 데모 모드' if a.demo else ''})")
    print(f"보는 폴더: {root}")
    print("끄려면 Ctrl+C", flush=True)
    try:
        srv.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()

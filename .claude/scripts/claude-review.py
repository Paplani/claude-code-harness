#!/usr/bin/env python3
"""맥락을 모르는 새 세션으로 산출물을 독립 검토한다. 검토자는 문제만 쓰고 고칠 방법은 쓰지 않는다(고칠 방법은 메인이 정한다).
사용법: .claude/scripts/claude-review.py "<대상>[,<대상>...]" <관점> ["추가 지시"]
        .claude/scripts/claude-review.py "<대상>[,<대상>...]" 재확인 <고친 지적 파일> <고치기 전 커밋>
        .claude/scripts/claude-review.py --wait <작업 이름>     ("아직 검토 중"이라고 나오면 이것으로 이어서 기다린다)
  관점: 문서(요구사항+설계+검수 시나리오) | 구현(코드+보안+원문 대조) | 재확인 | 인계 | 일반
  검토는 세 번이다: 문서 한 번, 구현 한 번, 재확인 한 번. 같은 관점을 또 하거나, 세 번에 들지 않는 인계·일반 관점을 하려면
  (첫 번이어도) 사용자에게 이유를 말하고 허락받은 뒤 REVIEW_MORE="사용자지시 N줄"을 앞에 붙여 실행한다(그 줄에 사용자의 말이 있어야 한다).
  구현 관점의 대상에 harness.json source_files(고객 원문·답의 글 사본)가 있으면 원문 대조 항목(7)을 더한다.
검토 모델(사용자 2026-12-04): 문서 = Neon(agy) · 구현·재확인 = Codex · 인계·일반 = Opus(claude).
  못 쓰거나(명령 없음, Gemini 한도 REVIEW_AGY_MIN% 미만) 실패하면 Codex·Neon 중 다른 쪽, 그다음 Opus로 넘기고 알린다.
  REVIEW_ENGINE=neon|codex|opus 로 하나만 쓸 수 있다(넘기지 않음).
  모델 이름: REVIEW_AGY_MODEL(기본 gemini-4-neon-high) REVIEW_CODEX_MODEL(기본 gpt-6.1-sol) REVIEW_MODEL(기본 opus)
시간: 검토는 뒤에서 돌고, 이 명령은 REVIEW_WAIT초(기본 540)까지 기다린다. 그 안에 안 끝나면 exit 3과 --wait 명령을 알려 준다.
  모델 하나가 REVIEW_TIMEOUT초(기본 1800)를 넘으면 실패로 보고 다음 모델로 넘긴다.
결과:   .claude/reviews/<대상>_<관점>_<모델>_<시각>_<번호>.md   (모두 실패하면 ..._FAILED.md)
대상 경로는 저장소 루트 기준이다. 여러 개면 쉼표로 나눈다(빈칸으로 나눠도 모두 있는 경로면 받는다).

사용량: 모델을 부를 때마다 .claude/state/logs/review-usage.log 에 JSON 한 줄. engine: claude | codex | agy,
  status: ok | failed | skipped. codex·agy 토큰은 그 계정(OpenAI·Google) 한도에서 나가므로 token-report.py가 따로 보여 준다.
  모르는 값은 null. cost_usd는 Claude Code가 계산한 값이라 실제 청구액과 다를 수 있다. 로그 쓰기 실패는 경고만 한다.

격리 1: 커밋된 파일(HEAD)만 저장소 밖 임시 폴더에 꺼내 그 복사본을 검토한다. 대상에 커밋 안 된 변경이 있으면 시작하지 않는다.
  복사본에는 .env(커밋되지 않음), Git 이력(최근 커밋 제목이 검토자에게 보이는 것을 막음), 작성자의 결론
  (.claude/handoff·reviews·state)이 없다. 대상으로 직접 준 것만 남긴다.
격리 2: claude는 --safe-mode 로 CLAUDE.md·플러그인(claude-mem 등)·훅·MCP·자동 메모리를 끈다.
  (2026-12-01 확인: 끄지 않은 실행은 메모리·claude-mem 기록·CLAUDE.md·MCP가 모두 보였고, 끈 실행은 모두 안 보였다)
  codex·agy는 CLAUDE.md를 저절로 읽지 않는다(2026-12-04 시험). codex는 AGENTS.md를 읽는데 하네스에는 없다.
  codex는 읽기 전용 샌드박스(-s read-only, 기록 안 남김), agy는 --sandbox 로 돈다.
한계: 원본 저장소의 절대 경로를 알면 검토자는 복사본 밖을 읽을 수 있다. 검토자에게 원본 경로를 주지 않는다.
"""
import hashlib, json, os, re, shutil, signal, subprocess, sys, tempfile, time

sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
import harness_lib

SELF = os.path.join(ROOT, ".claude/scripts/claude-review.py")
HC = os.path.join(ROOT, ".claude/harness.json")
USAGE_LOG = os.path.join(ROOT, ".claude/state/logs/review-usage.log")
JOBS = os.path.join(ROOT, ".claude/state/review-jobs")
REVIEWS = os.path.join(ROOT, ".claude/reviews")
LENSES = ("문서", "구현", "재확인", "인계", "일반")


def num(v, default):
    """환경변수의 숫자. 숫자가 아니면 default."""
    try: return int(v)
    except (TypeError, ValueError): return default


WAIT_MAX = num(os.environ.get("REVIEW_WAIT") or "540", 0)
TO = os.environ.get("REVIEW_TIMEOUT") or "1800"


def die(msg, code=2):
    print(msg, file=sys.stderr)
    sys.exit(code)


def need(args, i, msg):
    """꼭 있어야 하는 인자. 없거나 비었으면 알리고 끝낸다."""
    if len(args) > i and args[i]:
        return args[i]
    die(f"claude-review.py: {msg}", 1)


def read_bytes(path):
    try:
        with open(path, "rb") as f: return f.read()
    except OSError:
        return b""


# ---------- jq를 대신하는 것 ----------
class JqError(Exception):
    """jq가 실행 오류를 내던 자리(예: 글자에 .키)."""


def json_stream(text):
    """이어 붙은 JSON 값을 차례로 읽는다(jq가 입력을 읽는 방식). 깨진 곳에서 ValueError."""
    dec, i, n = json.JSONDecoder(), 0, len(text)
    while True:
        while i < n and text[i] in " \t\r\n": i += 1
        if i >= n: return
        v, i = dec.raw_decode(text, i)
        yield v


def idx(v, k):
    """jq의 .k : 객체면 값(없으면 null), null이면 null, 그 밖에는 오류."""
    if v is None: return None
    if isinstance(v, dict): return v.get(k)
    raise JqError(f'Cannot index {type(v).__name__} with "{k}"')


def alt(a, b):
    """jq의 a // b (b는 필요할 때만 계산한다)."""
    return b() if a is None or a is False else a


def is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def jq_r(v):
    """jq -r 이 값을 쓰는 모양: 글자는 그대로, 나머지는 JSON."""
    if isinstance(v, str): return v
    if v is None or isinstance(v, (bool, int, float)): return json.dumps(v)
    return json.dumps(v, ensure_ascii=False, indent=2)


def nonblank(s):
    return isinstance(s, str) and re.search(r"\S", s) is not None


def pick(v):
    """claude 출력이 배열이면 마지막 result 항목, 아니면 그대로."""
    if isinstance(v, list):
        r = [x for x in v if isinstance(x, dict) and x.get("type") == "result"]
        return r[-1] if r else None
    return v


def result_claude(v):
    u = pick(v)
    if idx(u, "type") == "result" and idx(u, "is_error") is False:
        r = idx(u, "result")
        if nonblank(r): return r
    return None


def result_agy(v):
    if idx(v, "status") == "SUCCESS":
        r = idx(v, "response")
        if nonblank(r): return r
    return None


# ---------- 기다리기: 끝나면 결과 경로(exit 0) 또는 실패(exit 1). 시간이 다 되면 exit 3 ----------
def wait_job(j, proc=None):
    j = j.rstrip("/"); name = os.path.basename(j); done = os.path.join(j, "done")
    t = 0
    while True:
        if os.path.isfile(done):
            lines = harness_lib.read_text(done).split("\n")
            st, res = lines[0], (lines[1] if len(lines) > 1 else "")
            notes = read_bytes(os.path.join(j, "notes"))
            if notes:
                sys.stderr.flush(); sys.stderr.buffer.write(notes); sys.stderr.flush()
            if st == "ok":
                print(res); sys.exit(0)
            die(f"검토 실패: {res}", 1)
        if proc is not None:
            proc.poll()                                 # 끝난 작업을 거둔다(안 거두면 죽은 것이 살아 있는 것으로 보인다)
        pid = harness_lib.read_text(os.path.join(j, "pid")).rstrip("\n")
        if pid and not harness_lib.alive(pid):
            time.sleep(1)
            if os.path.isfile(done): continue
            res = os.path.join(REVIEWS, f"{name}_FAILED.md"); os.makedirs(REVIEWS, exist_ok=True)
            rel = j[len(ROOT) + 1:] if j.startswith(ROOT + "/") else j
            log = read_bytes(os.path.join(j, "log")).split(b"\n")
            tail = b"\n".join(log[-21:] if log[-1] == b"" else log[-20:])     # 마지막 20줄
            with open(res, "wb") as f:
                f.write(f"# REVIEW FAILED (검토 작업이 결과 없이 끝남)\n\n작업 기록: {rel}/log\n\n".encode("utf-8") + tail)
            with open(done, "w", encoding="utf-8") as f: f.write(f"failed\n{res}\n")
            continue
        if t >= WAIT_MAX: break
        time.sleep(1); t += 1
    print(f"아직 검토 중입니다. 다른 일을 하지 말고 이 명령을 다시 실행하세요(Bash timeout 600000): .claude/scripts/claude-review.py --wait {name}")
    sys.exit(3)


# ---------- 모델 ----------
def model_of(e):
    return {"claude": os.environ.get("REVIEW_MODEL") or "opus",
            "codex": os.environ.get("REVIEW_CODEX_MODEL") or "gpt-6.1-sol",
            "agy": os.environ.get("REVIEW_AGY_MODEL") or "gemini-4-neon-high"}[e]


def name_of(e):
    return {"claude": "Claude", "codex": "Codex", "agy": "Neon"}[e]


def limited(cmd, seconds, **kw):
    """시간 제한을 두고 실행한다. 종료 코드는 셸과 같게: 제한을 넘으면 142(SIGALRM), 신호로 죽으면 128+번호."""
    try:
        r = subprocess.run(cmd, timeout=seconds if seconds and seconds > 0 else None, **kw)
    except subprocess.TimeoutExpired:
        return 142, b""
    except FileNotFoundError:
        return 127, b""
    except OSError:
        return 126, b""
    return (128 - r.returncode if r.returncode < 0 else r.returncode), (r.stdout or b"")


def avail(E, e):
    """쓸 수 있으면 "". 못 쓰면 이유."""
    # REVIEW_SKIP 환경변수 또는 harness.json의 review_skip 목록에 있으면 바로 건너뛴다(미구독 엔진 등)
    hc = harness_lib.read_json(E["HC"])
    skip = hc.get("review_skip") if isinstance(hc, dict) else None
    if f",{e}," in f",{os.environ.get('REVIEW_SKIP', '')}," or (isinstance(skip, (list, str)) and e in skip):
        return "설정(review_skip)에서 건너뜀"
    if not shutil.which(e):
        return f"{e} 명령이 없음"
    if e == "agy":
        code, out = limited(["agy", "usage"], 60, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        left = []                                       # Gemini 줄의 "Remaining" 가운데 가장 적게 남은 것
        if code == 0:
            for line in out.decode("utf-8", "replace").split("\n"):
                if line.startswith("Gemini") and "Remaining" in line:
                    f = line.split("\t")
                    left.append(f[2].replace("%", "") if len(f) > 2 else "")
        def key(x):
            m = re.match(r"\s*-?[0-9]*\.?[0-9]*", x)
            try: return (float(m.group(0)), x)
            except ValueError: return (0.0, x)
        low = sorted(left, key=key)[0] if left else ""
        if re.fullmatch(r"[0-9]+", low) and int(low) < num(os.environ.get("REVIEW_AGY_MIN") or "5", 5):
            return f"Gemini 한도가 {low}% 남음"
    return ""


def conf(hc, key):
    return jq_r(hc.get(key)).rstrip("\n") if isinstance(hc, dict) else ""


def prompt(E, e):
    """검토자에게 줄 글(끝에 줄바꿈 하나)."""
    hc = harness_lib.read_json(E["HC"])
    allowed = E["BASH_ALLOWED"]
    if e == "claude":
        tools = f"- 쓸 수 있는 도구: Read, Grep, Glob, 그리고 Bash의 {allowed}. 다른 명령은 거부된다."
    else:
        tools = f"- 명령은 읽기와 계산({allowed}, cat, grep)만 쓴다. 파일을 만들거나 고치는 명령, 네트워크를 쓰는 명령은 쓰지 마라."
    return f"""너는 이 프로젝트의 독립 검토자다. 다른 사람이 만든 산출물을 처음 보는 입장에서 비판적으로 검사한다.
작성자의 의도나 요약은 일부러 주지 않았다. 파일 자체만 보고 판단하라.

## 프로젝트 맥락
- 무엇을 만드나: {conf(hc, "project")} — {conf(hc, "about")}
- 언어와 기술: {conf(hc, "stack")}
- 고객 원문과 데이터: {conf(hc, "sources")}
- 프로젝트 문서: 요구사항.md(무엇, 검수 시나리오 포함), 설계.md(어떻게), 설계_프로젝트구조.md(코드 구조·단계), CLAUDE.md(규칙)
- 지금 폴더는 커밋된 파일만 꺼낸 복사본이다. 여기 있는 파일이 곧 커밋 대상이다.
- 원칙: 고객이 정하지 않은 부분은 개발자가 임의로 확정하지 않는다. 업무 해석(지표·경계값·데이터 의미·범위·권한 규칙·오류 처리)은 질문(Q)으로 묻고, 가정(DEC)은 기술 세부에만 쓴다.

## 검토 대상
{E["TARGET"]}

## 관점: {E["LENS"]}
{E["CHECK"]}

{E["EXTRA"]}

## 규칙
- 파일을 절대 수정하지 마라. 읽기와 계산만 한다.
- 이 폴더 밖의 파일은 읽지 마라. 비밀번호 파일(.env)은 어디에 있든 열지 마라.
- 검토 대상 밖의 파일은 이해하는 데만 쓰고, 지적은 검토 대상 안의 것만 하라.
{tools}
- 지적마다 근거(파일:줄 인용, 계산 결과)를 붙여라. 근거를 못 대면 지적하지 말고 '확인 필요'로 따로 모아라.
- 위치는 `파일:줄`(이 폴더 기준 상대 경로)로만 적어라. 링크나 절대 경로는 쓰지 마라. 이 복사본은 검토 뒤 지워진다.
- 사소한 문체 지적은 빼라.

## 출력 형식 (한국어, 마크다운)
- 지적마다 "### 지적 N [심각|중요|경미] 제목"으로 시작하고(N은 1부터), 위치 / 문제 / 근거 / 실제로 생기는 일을 적어라. 심각한 것부터.
- 고칠 방법은 쓰지 마라. 앞뒤 사정을 아는 담당이 정한다.
- 이어서 '확인 필요'(근거 부족)와 '검증 통과'(확인했더니 문제없던 주요 주장)를 짧게 적는다.
- 맨 마지막 줄에 "지적 합계: N"을 적는다. 없으면 0이다.
"""


def engine(E, cmd, data=None):
    """복사본 폴더에서 엔진을 돌린다. stdout → TMP, stderr → ERR. 종료 코드를 돌려준다."""
    with open(E["TMP"], "wb") as out, open(E["ERR"], "wb") as err:
        if not os.path.isdir(E["COPY"]):
            err.write(f"claude-review.py: 복사본 폴더가 없습니다: {E['COPY']}\n".encode("utf-8")); return 1
        kw = {"input": data} if data is not None else {"stdin": subprocess.DEVNULL}
        code, _ = limited(cmd, num(E["TO"], 0), cwd=E["COPY"], stdout=out, stderr=err, **kw)
        if code in (126, 127):
            err.write(f"claude-review.py: {cmd[0]}: 실행하지 못했습니다\n".encode("utf-8"))
    return code


def extract(E, fn):
    """jq -er 을 대신한다: TMP의 JSON 값마다 fn으로 검토 글을 꺼내 TMP.md에 쓴다. 꺼냈으면 참.
    JSON이 깨졌거나, 오류 표시가 있거나, 글이 비면 실패로 본다."""
    out, state, any_out, why = [], "none", False, ""
    try:
        for v in json_stream(read_bytes(E["TMP"]).decode("utf-8", "replace")):
            try:
                r = fn(v)
            except JqError as x:
                state, why = "error", str(x); continue
            if r is None:
                state = "none"
            else:
                out.append(r); state, any_out = "ok", True
    except ValueError as x:
        state, why = "error", str(x)
    with open(E["TMP"] + ".md", "wb") as f:
        f.write("".join(x + "\n" for x in out).encode("utf-8", "replace"))
    if why:
        with open(E["ERR"], "ab") as f:
            f.write(f"claude-review.py: 출력(JSON)을 읽지 못했습니다: {why}\n".encode("utf-8", "replace"))
    return state == "ok" or (state == "none" and any_out)


def run_claude(E):
    code = engine(E, ["claude", "-p", prompt(E, "claude").rstrip("\n"),
                      "--model", model_of("claude"),
                      "--safe-mode",
                      "--strict-mcp-config",
                      "--tools", "Read,Grep,Glob,Bash",
                      "--allowedTools", *E["ALLOW"],
                      "--disallowedTools", f"Read(/{E['ROOT']}/**)", "Bash(git:*)", "Bash(rm:*)", "Bash(mv:*)", "Bash(cp:*)",
                      "--no-session-persistence",
                      "--output-format", "json"])
    # 검토 글만 꺼낸다. JSON이 깨졌거나, 오류 표시가 있거나, 글이 비면 실패로 본다
    parsed = extract(E, result_claude)
    return code, (code == 0 and parsed and os.path.getsize(E["TMP"] + ".md") > 0)


def run_codex(E):
    md = E["TMP"] + ".md"
    code = engine(E, ["codex", "exec", "-m", model_of("codex"), "-s", "read-only", "--skip-git-repo-check", "--ephemeral",
                      "-C", E["COPY"], "--json", "-o", md, "-"], data=prompt(E, "codex").encode("utf-8"))
    return code, (code == 0 and nonblank(read_bytes(md).decode("utf-8", "replace")))


def run_agy(E):
    code = engine(E, ["agy", "--model", model_of("agy"), "--sandbox", "--output-format", "json", "-p", prompt(E, "agy").rstrip("\n")])
    parsed = extract(E, result_agy)
    return code, (code == 0 and parsed and os.path.getsize(E["TMP"] + ".md") > 0)


RUNNERS = {"claude": run_claude, "codex": run_codex, "agy": run_agy}


def usage_of(E, e):
    """엔진마다 다른 출력에서 사용량을 같은 모양으로 꺼낸다. 값 하나에 객체 하나(못 읽으면 [{}])."""
    out = []
    try:
        if e == "claude":
            for v in json_stream(read_bytes(E["TMP"]).decode("utf-8", "replace")):
                u = pick(v); u = u if isinstance(u, dict) else {}
                def tot(k):
                    mu = u.get("modelUsage")
                    if not isinstance(mu, dict): return None
                    s = None
                    for x in [idx(m, k) for m in mu.values()]:
                        if x is None: continue
                        if not is_num(x) or not (s is None or is_num(s)): raise JqError("add")
                        s = x if s is None else s + x
                    return s
                use = lambda k: (lambda: idx(idx(u, "usage"), k))
                out.append({"turns": u.get("num_turns"),
                            "input": alt(tot("inputTokens"), use("input_tokens")),
                            "output": alt(tot("outputTokens"), use("output_tokens")),
                            "cache_write": alt(tot("cacheCreationInputTokens"), use("cache_creation_input_tokens")),
                            "cache_read": alt(tot("cacheReadInputTokens"), use("cache_read_input_tokens")),
                            "cost_usd": u.get("total_cost_usd")})
        elif e == "codex":
            lines = [x for x in read_bytes(E["TMP"]).split(b"\n") if b'"turn.completed"' in x]
            for v in json_stream(lines[-1].decode("utf-8", "replace")) if lines else []:
                u = idx(v, "usage")
                a, b = alt(idx(u, "input_tokens"), lambda: 0), alt(idx(u, "cached_input_tokens"), lambda: 0)
                if not (is_num(a) and is_num(b)): raise JqError("-")
                out.append({"turns": None, "input": a - b, "output": idx(u, "output_tokens"),
                            "reasoning": idx(u, "reasoning_output_tokens"), "cache_write": 0,
                            "cache_read": idx(u, "cached_input_tokens"), "cost_usd": None})
        elif e == "agy":
            for v in json_stream(read_bytes(E["TMP"]).decode("utf-8", "replace")):
                t = idx(v, "num_turns"); u = idx(v, "usage")
                if isinstance(t, str):
                    s = t.strip()
                    t = (float(s) if re.search(r"[.eE]", s) else int(s)) if re.fullmatch(r"-?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?", s) else None
                elif not is_num(t):
                    t = None
                out.append({"turns": t, "input": idx(u, "input_tokens"), "output": idx(u, "output_tokens"),
                            "reasoning": idx(u, "thinking_tokens"), "cache_write": 0,
                            "cache_read": idx(u, "cache_read_tokens"), "cost_usd": None})
    except (JqError, ValueError):
        return [{}]
    return out or [{}]


def log_usage(E, e, status, note="", t0=0):
    """사용량 한 줄. status = ok | failed | skipped."""
    us = [{}] if status == "skipped" else usage_of(E, e)
    try:
        if len(us) != 1 or not isinstance(us[0], dict):
            raise ValueError("사용량 값이 하나가 아님")
        d = {"time": harness_lib.now(), "target": E["TARGET"], "lens": E["LENS"], "engine": e, "model": model_of(e),
             "status": status, "seconds": int(time.time()) - int(t0)}
        d.update(us[0])
        if note: d["note"] = note
        os.makedirs(os.path.dirname(E["USAGE_LOG"]), exist_ok=True)
        with open(E["USAGE_LOG"], "a", encoding="utf-8") as f: f.write(harness_lib.compact(d) + "\n")
    except (OSError, ValueError):
        print(f"경고: 사용량 기록 실패 ({E['USAGE_LOG']})", file=sys.stderr, flush=True)


def tail_c(path, n=4000):
    """파일의 끝 n바이트(끝 줄바꿈은 뗀다)."""
    return read_bytes(path)[-n:].replace(b"\0", b"").rstrip(b"\n")


# ---------- 뒤에서 도는 검토 작업 (직접 부르지 않는다) ----------
def on_term(signum, frame):
    raise SystemExit(128 + signum)                  # finally에서 복사본을 지우고 끝난다


def run_job(J):
    with open(os.path.join(J, "env.json"), encoding="utf-8") as f: E = json.load(f)
    with open(os.path.join(J, "pid"), "w") as f: f.write(f"{os.getpid()}\n")
    signal.signal(signal.SIGTERM, on_term); signal.signal(signal.SIGHUP, on_term)
    try:
        E["TMP"], E["ERR"] = os.path.join(E["WORK"], "out"), os.path.join(E["WORK"], "err")
        notes, fails = "", b""
        for e in E["CHAIN"]:
            t0 = time.time()
            why = avail(E, e)
            if why:
                notes += f"- {name_of(e)} 건너뜀: {why}\n"; log_usage(E, e, "skipped", why, t0); continue
            for p in (E["TMP"], E["ERR"]):
                open(p, "wb").close()
            try: os.remove(E["TMP"] + ".md")
            except OSError: pass
            code, ok = RUNNERS[e](E)
            M = model_of(e)
            if ok:
                out = os.path.join(E["ROOT"], ".claude/reviews", f"{E['NAME']}_{E['LENS']}_{M}_{E['ID']}.md")
                with open(out, "wb") as f:
                    f.write(f"<!-- 대상: {E['TARGET']} · 관점: {E['LENS']} · 엔진: {e} · 모델: {M} · 시각: {E['ID'].rsplit('_', 1)[0]} -->\n".encode("utf-8"))
                    if E.get("HEAD"): f.write(f"<!-- 검토 커밋: {E['HEAD']} -->\n".encode("utf-8"))   # 검토한 복사본의 커밋(팀 방식의 PR 검사가 "검토 뒤에 바뀌었나"를 본다)
                    f.write(b"\n")
                    f.write(read_bytes(E["TMP"] + ".md"))
                log_usage(E, e, "ok", "", t0)
                if notes:
                    with open(os.path.join(J, "notes"), "w", encoding="utf-8") as f:
                        f.write(f"정한 모델로 검토하지 못해 다른 모델로 넘겼습니다(사용자에게 알리세요):\n{notes}- {name_of(e)}({M})가 검토함\n")
                with open(os.path.join(J, "done"), "w", encoding="utf-8") as f: f.write(f"ok\n{out}\n")
                return 0
            log_usage(E, e, "failed", "", t0)
            notes += f"- {name_of(e)}({M}) 실패: exit {code}\n"
            fails += (f"## {name_of(e)} ({M}), exit {code}\n\n### stdout (끝 4000자)\n".encode("utf-8") + tail_c(E["TMP"])
                      + "\n\n### stderr (끝 4000자)\n".encode("utf-8") + tail_c(E["ERR"]) + b"\n\n")
        fail = os.path.join(E["ROOT"], ".claude/reviews", f"{E['NAME']}_{E['LENS']}_{E['ID']}_FAILED.md")
        with open(fail, "wb") as f:
            f.write(f"# REVIEW FAILED (모든 모델 실패)\n\n{notes}\n".encode("utf-8") + fails)
        with open(os.path.join(J, "done"), "w", encoding="utf-8") as f: f.write(f"failed\n{fail}\n")
        return 1
    finally:
        if E.get("WORK"):
            shutil.rmtree(E["WORK"], ignore_errors=True)


# ---------- 새 검토 ----------
def git(*a, **kw):
    return subprocess.run(["git", "-C", ROOT, *a], **kw)


def committed(path):
    return git("cat-file", "-e", f"HEAD:./{path}", stderr=subprocess.DEVNULL).returncode == 0


def split_targets(raw):
    """대상 글 → 경로 목록. 그대로 있는 경로면 하나, 쉼표가 있으면 쉼표로, 아니면 빈칸으로 나눈다."""
    if os.path.exists(f"{ROOT}/{raw}"):
        return [raw]
    line = raw.split("\n")[0]
    if "," in raw:
        parts = line.split(",")
        return parts[:-1] if parts and parts[-1] == "" else parts
    return [x for x in re.split(r"[ \t]+", line) if x]


def clean_target(x):
    x = x.strip()
    if x.startswith(ROOT + "/"): x = x[len(ROOT) + 1:]
    while x.startswith("./"): x = x[2:]
    return x[:-1] if x.endswith("/") else x


def cp_r(src, dst):
    """cp -R src dst (링크는 링크로 옮긴다)."""
    if os.path.isdir(dst) and not os.path.islink(dst):
        dst = os.path.join(dst, os.path.basename(src))
    if os.path.isdir(src) and not os.path.islink(src):
        shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True)
    else:
        shutil.copy2(src, dst, follow_symlinks=False)


def make_copy(work, copy, targets):
    """커밋된 파일(HEAD)만 copy에 꺼내고, 작성자의 결론과 .env를 뺀다."""
    env = dict(os.environ, GIT_INDEX_FILE=os.path.join(work, "index"))
    for a in (("read-tree", "HEAD"), ("checkout-index", "-a", f"--prefix={copy}/")):
        r = git(*a, env=env)
        if r.returncode: sys.exit(r.returncode)
    keep = os.path.join(work, "keep")
    for d in (".claude/handoff", ".claude/reviews", ".claude/state"):
        full = os.path.join(copy, d)
        if any(t == d or t.startswith(d + "/") for t in targets):    # 대상으로 준 것만 남긴다
            if d in targets: continue
            os.makedirs(keep, exist_ok=True)
            for t in targets:
                if t.startswith(d + "/"):
                    os.makedirs(os.path.join(keep, os.path.dirname(t)), exist_ok=True)
                    cp_r(os.path.join(copy, t), os.path.join(keep, t))
            shutil.rmtree(full, ignore_errors=True)
            shutil.copytree(keep, copy, symlinks=True, dirs_exist_ok=True)
        else:
            shutil.rmtree(full, ignore_errors=True)
    _ext = harness_lib.ext(ROOT)
    for d in (_ext.review_exclude() if _ext else ()):                # 부가 기능(팀 방식 등): 검토자에게 주지 않을 폴더
        if not any(t == d or t.startswith(d + "/") for t in targets):
            shutil.rmtree(os.path.join(copy, d), ignore_errors=True)
    for dp, _ds, fs in os.walk(copy):
        for n in fs:
            p = os.path.join(dp, n)
            if (n == ".env" or n.startswith(".env.")) and not n.startswith(".env.example") and os.path.isfile(p) and not os.path.islink(p):
                os.remove(p)
    try: os.remove(os.path.join(work, "index"))
    except OSError: pass


CHECKS = {
    "문서": """[요구사항]
1. 고객 원문과 어긋나거나 빠진 요구사항 (원문 줄을 인용)
2. 데이터에 관한 주장(건수·비율·형식)이 실제 데이터와 맞는지 — python3로 직접 계산해서 확인
3. 고객 확인 없이 확정한 사항(답변끼리 다른데 한쪽이 우선이라고 정한 것 포함), 빠진 질문, 업무 해석이 가정으로 처리된 것
4. 모호한 점과 해석이 둘 이상인 점이 남았는지
[설계]
5. 요구사항과 설계가 어긋나거나 빠진 곳, 문서끼리의 모순
6. 기술 사실의 정확성(버전은 설계.md에 적힌 것 기준). 확신이 없으면 '확인 필요'로 표시
7. 검수 시나리오를 이 설계로 통과할 수 있는지
[검수 시나리오 — 시험하는 담당(qa)이 이것만 보고 시험한다]
8. 요구사항.md의 검수 시나리오에서 빠지거나 흐린 것: 경계값(같음·넘음), 역할마다 막혀야 할 것, 오류 처리(상태 코드·오류 코드·문구·화면 동작), 중복 제출·동시 요청, 빈 데이터.
   이 항목만은 빠진 시나리오를 '전제 / 단계 / 기대값'으로 구체적으로 적어라(그것이 지적 내용이다). 기대값은 요구사항·설계에 있는 값만 쓰고, 없으면 지어내지 말고 '확인 필요'에 적어라.""",
    "구현": """[코드]
1. 버그와 예외 처리 누락 (재현 입력과 함께)
2. 요구사항·설계와 다른 동작
3. 테스트가 실제로 검증하는 것과 빠진 경우
[보안]
4. 권한 우회 경로와 입력 검증 누락 (공격 순서를 구체적으로)
5. 인증·세션 처리 (있는 경우)
6. 비밀번호·접속 정보 노출 (코드, 설정, 문서, 커밋 대상)""",
    "재확인": """재확인/고친지적.md의 지적을 하나씩, 재확인/바뀐것.diff와 지금 코드를 열어 확인하라.
1. 지적마다 '고쳐짐' / '안 고쳐짐' / '알 수 없음' 중 하나로 판정하고 근거(파일:줄)를 적어라.
2. 바뀐 줄 때문에 새로 생긴 문제만 '새 문제'로 적어라. 바뀌지 않은 곳은 검토하지 마라.
3. "지적 합계" 줄 바로 앞에 판정을 센 요약을 꼭 이 모양의 한 줄로 적어라(N은 숫자): 재확인 요약: 고쳐짐 N · 안 고쳐짐 N · 알 수 없음 N · 새 문제 N""",
    "인계": """너는 이 프로젝트를 처음 맡은 새 세션이다. 대상 인계 파일과, 그 파일이 직접 가리키는 문서만 읽고 아래에 답하라.
1. 지금 프로젝트는 어느 단계이고 무엇이 끝났나?
2. 다음에 할 첫 행동은 정확히 무엇인가? (파일·명령 수준으로)
3. 하지 말아야 할 것, 이미 실패한 방법은?
4. 사용자 결정을 기다리는 것은?
5. 마감은 언제이고 그때까지 무엇을 내야 하나?
6. 고객과 주고받을 것은?
답하지 못했거나 추측해야 했던 항목을 [중요]로 지적하라. 오래됐거나 서로 맞지 않는 정보도 지적하라.""",
    "일반": "1. 사실 오류 2. 내부 모순 3. 빠진 것 4. 초보자가 읽기 어려운 곳",
}


def source_files(hc):
    """harness.json source_files의 항목들(jq -r '.source_files // [] | .[]' 의 줄들)."""
    v = hc.get("source_files") if isinstance(hc, dict) else None
    if v is None or v is False: v = []
    items = v if isinstance(v, list) else (list(v.values()) if isinstance(v, dict) else [])
    return [line for x in items for line in jq_r(x).split("\n")]


def check_for(lens, targets, hc):
    """관점마다 볼 것. 구현 관점은 대상에 고객 원문·답의 글 사본(harness.json source_files)이 있으면 원문 대조를 더한다."""
    check = CHECKS[lens]
    if lens != "구현":
        return check
    srcs = []
    for s in source_files(hc):
        while s.startswith("./"): s = s[2:]
        if s.endswith("/"): s = s[:-1]
        if s and any(t == s or t.startswith(s + "/") or s.startswith(t + "/") for t in targets):
            srcs.append(s)
    for s in srcs:
        if not committed(s):
            die(f"원문 대조에 쓸 파일이 커밋돼 있지 않습니다: {s} (harness.json source_files를 고치거나 커밋한 뒤 다시 실행하세요)")
        if git("status", "--porcelain", "--", s, stdout=subprocess.PIPE).stdout.strip(b"\n"):
            die(f"원문 대조에 쓸 파일에 커밋 안 된 변경이 있습니다: {s} (커밋한 뒤 다시 실행하세요)")
    if srcs:
        check += f"\n[원문 대조]\n7. 고객 원문·답 파일({','.join(srcs)})에 적힌 요구와 답마다 구현과 시험 근거가 있는지. 빠지거나 다르게 만든 것을 원문 파일:줄과 코드 위치로 적어라."
    return check


def short_name(targets):
    """결과 파일명이 OS 한도(255바이트, 한글은 3바이트/자)를 넘지 않게 60바이트를 넘으면 앞부분 + 해시로 줄인다."""
    raw = "+".join(os.path.basename(x).replace(" ", "_").replace("/", "_") for x in targets)
    if len(raw.encode("utf-8")) <= 60:
        return raw
    h = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:6]
    out, used = [], 0
    for ch in raw:
        b = len(ch.encode("utf-8"))
        if used + b > 50: break
        out.append(ch); used += b
    return "".join(out).rstrip("+_-") + "_" + h


def done_count(lens):
    """이 관점으로 끝낸(ok) 검토 수. 기록이 깨진 곳부터는 세지 않는다."""
    n = 0
    try:
        for v in json_stream(read_bytes(USAGE_LOG).decode("utf-8", "replace")):
            if isinstance(v, dict) and v.get("lens") == lens and v.get("status") == "ok": n += 1
    except ValueError:
        pass
    return n


def allowed_by_user():
    """REVIEW_MORE="사용자지시 N줄"이고 사용자지시.md의 그 줄이 사용자의 말(> …)인가."""
    ns = [m.group(1) for m in (re.fullmatch(r"사용자지시 ([0-9]+)줄", x) for x in os.environ.get("REVIEW_MORE", "").split("\n")) if m]
    if len(ns) != 1 or int(ns[0]) < 1:
        return False
    lines = harness_lib.read_text(os.path.join(ROOT, ".claude/handoff/사용자지시.md")).split("\n")
    n = int(ns[0])
    return n <= len(lines) and lines[n - 1].startswith("> ") and len(lines[n - 1]) > 2


def new_review(args):
    if not shutil.which("git"):
        die("git 명령이 없습니다")
    target_in = need(args, 0, "검토할 파일 또는 폴더를 지정하세요 (저장소 루트 기준, 여러 개면 쉼표로 나눔)")
    lens = args[1] if len(args) > 1 and args[1] else "일반"
    extra = args[2] if len(args) > 2 else ""
    if lens not in LENSES:
        die(f"관점은 문서|구현|재확인|인계|일반 중 하나: {lens}")
    eng = os.environ.get("REVIEW_ENGINE", "")
    if eng == "":
        chain = {"문서": ["agy", "codex", "claude"], "구현": ["codex", "agy", "claude"], "재확인": ["codex", "agy", "claude"]}.get(lens, ["claude"])
    elif eng in ("neon", "agy"): chain = ["agy"]
    elif eng == "codex": chain = ["codex"]
    elif eng in ("opus", "claude"): chain = ["claude"]
    else: die(f"REVIEW_ENGINE은 neon | codex | opus 중 하나: {eng}")
    done = done_count(lens)
    if (done > 0 or lens in ("인계", "일반")) and not allowed_by_user():
        if done > 0:
            die(f"'{lens}' 검토는 이미 {done}번 했습니다(검토는 문서·구현·재확인 한 번씩). 더 하려면 사용자에게 이유를 말하고 허락받은 뒤 REVIEW_MORE=\"사용자지시 N줄\"을 붙이세요")
        die(f"'{lens}' 검토는 정해진 세 번(문서·구현·재확인)에 들지 않아 첫 번부터 사용자 허락이 필요합니다(Opus로 돌아 비용이 큼). 사용자에게 이유를 말하고 허락받은 뒤 REVIEW_MORE=\"사용자지시 N줄\"을 붙이세요")
    try: jobs = sorted(x for x in os.listdir(JOBS) if not x.startswith("."))
    except OSError: jobs = []
    for name in jobs:  # 같은 관점이 돌고 있으면 그것을 기다리게 한다
        j = os.path.join(JOBS, name)
        if not os.path.isdir(j) or os.path.isfile(os.path.join(j, "done")) or harness_lib.read_text(os.path.join(j, "lens")).rstrip("\n") != lens:
            continue
        try:
            with open(os.path.join(j, "pid"), encoding="utf-8", errors="replace") as f: pid = f.read().rstrip("\n")
        except OSError:
            pid = "0"                                   # 막 만든 작업(pid를 아직 안 적음)은 도는 것으로 본다
        if harness_lib.alive(pid):
            die(f"'{lens}' 검토가 이미 돌고 있습니다. 새로 시작하지 말고 기다리세요: .claude/scripts/claude-review.py --wait {name}")
    hc = harness_lib.read_json(HC)
    if hc is None or hc is False:
        die("harness.json을 읽지 못했습니다")

    # ---- 대상 ----
    targets = [clean_target(x) for x in split_targets(target_in)]
    if not targets:
        die("claude-review.py: 검토할 파일 또는 폴더를 지정하세요 (저장소 루트 기준, 여러 개면 쉼표로 나눔)", 1)
    for x in targets:
        if x.startswith("/") or ".." in x:
            die(f"대상은 저장소 안의 상대 경로로 적으세요: {x}")
        if not committed(x):
            die(f"커밋된 대상이 아닙니다: {x} (커밋한 뒤 다시 실행하세요)")
    r = git("-c", "core.quotepath=false", "status", "--porcelain", "--", *targets, stdout=subprocess.PIPE)
    if r.returncode:
        sys.exit(r.returncode)
    dirty = r.stdout.decode("utf-8", "replace").rstrip("\n")
    if dirty:
        die(f"대상에 커밋 안 된 변경이 있습니다. 커밋한 뒤 다시 실행하세요:\n{dirty}")
    target = ",".join(targets)

    # ---- 재확인 입력 ----
    fixed = base = ""
    if lens == "재확인":
        fixed = need(args, 2, "재확인은 고친 지적 파일이 필요합니다"); base_in = need(args, 3, "재확인은 고치기 전 커밋이 필요합니다")
        extra = ""
        if not fixed.startswith("/"): fixed = f"{ROOT}/{fixed}"
        if not (os.path.exists(fixed) and os.path.getsize(fixed) > 0):
            die(f"고친 지적 파일이 없거나 비었습니다: {fixed}")
        r = git("rev-parse", "--verify", "-q", base_in + "^{commit}", stdout=subprocess.PIPE)
        if r.returncode:
            die(f"없는 커밋: {base_in}")
        base = r.stdout.decode("utf-8", "replace").rstrip("\n")

    # ---- 복사본 ----
    work = tempfile.mkdtemp(); copy = os.path.join(work, "repo"); os.makedirs(copy)
    handed = False
    try:
        make_copy(work, copy, targets)
        head_at = git("rev-parse", "-q", "--verify", "HEAD", stdout=subprocess.PIPE).stdout.decode("utf-8", "replace").strip()   # 복사본을 만든 때의 커밋
        if lens == "재확인":
            os.makedirs(os.path.join(copy, "재확인"), exist_ok=True)
            shutil.copyfile(fixed, os.path.join(copy, "재확인/고친지적.md"))
            diff = os.path.join(copy, "재확인/바뀐것.diff")
            with open(diff, "wb") as f:
                r = git("diff", base, "HEAD", "--", *targets, stdout=f)
            if r.returncode:
                sys.exit(r.returncode)
            if os.path.getsize(diff) == 0:
                die("그 커밋 뒤로 대상이 바뀌지 않았습니다")
        check = check_for(lens, targets, hc)

        # python3는 임의 명령을 실행할 수 있으므로(subprocess 등) 데이터 계산이 필요한 '문서' 관점에서만 허용한다.
        allow = ["Read", "Grep", "Glob", "Bash(wc:*)", "Bash(ls:*)", "Bash(head:*)"] + (["Bash(python3:*)"] if lens == "문서" else [])
        bash_allowed = "wc, ls, head, python3" if lens == "문서" else "wc, ls, head"

        # ---- 뒤에서 돌리고 기다린다 (Bash 한 번의 시간 제한 10분을 넘는 검토도 끝까지 가게) ----
        job_id = f"{time.strftime('%Y%m%d-%H%M%S')}_{os.getpid()}"; J = os.path.join(JOBS, job_id)
        os.makedirs(J, exist_ok=True); os.makedirs(REVIEWS, exist_ok=True)
        with open(os.path.join(J, "lens"), "w", encoding="utf-8") as f: f.write(lens + "\n")
        E = {"ROOT": ROOT, "HC": HC, "USAGE_LOG": USAGE_LOG, "TO": TO, "LENS": lens, "TARGET": target, "TARGETS": targets,
             "EXTRA": extra, "CHECK": check, "ALLOW": allow, "BASH_ALLOWED": bash_allowed, "CHAIN": chain,
             "WORK": work, "COPY": copy, "NAME": short_name(targets), "ID": job_id, "HEAD": head_at}
        with open(os.path.join(J, "env.json"), "w", encoding="utf-8") as f: json.dump(E, f, ensure_ascii=False, indent=1)
        try:
            with open(os.path.join(J, "log"), "wb") as lf:
                proc = subprocess.Popen([sys.executable, "-I", SELF, "--run", J], stdin=subprocess.DEVNULL, stdout=lf,
                                        stderr=subprocess.STDOUT, start_new_session=True)
        except OSError:
            shutil.rmtree(J, ignore_errors=True)        # 못 띄운 작업이 "도는 중"으로 남지 않게 한다
            raise
        handed = True                                   # 복사본은 이제 작업이 지운다
        with open(os.path.join(J, "pid"), "w") as f: f.write(f"{proc.pid}\n")
    finally:
        if not handed:
            shutil.rmtree(work, ignore_errors=True)
    wait_job(J, proc)


def main():
    harness_lib.utf8_stdio()
    args = sys.argv[1:]
    first = args[0] if args else ""
    if first == "--wait":                               # ---- 이어서 기다리기 ----
        name = need(args, 1, "기다릴 작업 이름이 필요합니다")
        j = os.path.join(JOBS, name)
        if "/" in name or not os.path.isdir(j):
            die(f"없는 검토 작업: {name}")
        wait_job(j)
    if first == "--run":
        sys.exit(run_job(need(args, 1, "작업 폴더가 필요합니다")))
    new_review(args)


if __name__ == "__main__":
    main()

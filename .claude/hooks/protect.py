"""PreToolUse 훅 본체 (protect-hook.py가 python3 -I로 실행). 프로젝트마다 다른 값은 .claude/harness.json에서 읽는다.

막는 것 (exit 2 + stderr 사유):
  1. 보호 파일 쓰기: harness.json의 protected, .env·.env.*(.env.example 제외), .claude/handoff/의 사용자지시.md·승인기록.md,
     성공 기준 승인 뒤의 성공기준.md. 무인 실행(HARNESS_UNATTENDED=1)이면 하네스 파일도
  2. 설계 확인 승인 전의 앱 코드 쓰기(harness.json의 app). 승인한 설계_요약.md가 바뀌었거나 요구 변경을 말했으면 다시 막는다
  3. 서브에이전트 쓰기 범위 (harness.json의 scope. 공통 허용: .claude/state/reports/, 저장소 밖)
  4. 작업을 지울 수 있는 Git 명령, DB 통째 삭제
  5. .env 내용 출력
  6. 사용자 전용 승인 스크립트 실행(agy-bridge.py, approve.py): 세션이 스스로 승인하지 못하게
  7. 팀 방식(harness.json에 team 절이 있을 때만. 설명: .claude/docs/team.md):
     쓸 수 없는 상태(base 브랜치, 작업이 아닌 브랜치, 끝낸 작업, 개인 상태가 다른 작업 것, 다른 작업에서 시작한 세션)의 쓰기·커밋,
     작업 종류가 바꿀 수 없는 파일(기능 작업의 공유 문서·하네스 파일, 공통 작업의 코드), 작업 범위(task.json의 scope) 밖,
     .claude/tasks/·.claude/reviews/ 쓰기(스크립트만 쓴다), .claude/local/ 읽기·쓰기(다른 작업의 개인 기록),
     허용 목록 밖의 Git 명령(브랜치를 옮기거나 합치는 일은 사용자가 터미널에서 task.py로), task.py의 list 말고 다른 명령.
     팀 판정은 쓰기·명령을 검사할 때만 한다(읽기 도구에서는 git을 띄우지 않는다).

묻는 것 (exit 0 + permissionDecision "ask": 사용자에게 확인 창이 뜬다):
  대화형 세션이 하네스 파일(HARNESS)을 고치거나 지우려 할 때. 무인 실행에서는 위 1번대로 막는다.
  하네스 자체를 고치는 중이면 사용자가 터미널에서 HARNESS_DEV=1로 claude를 띄워 끈다.

Bash는 따옴표·heredoc·주석·줄 잇기를 해석해 명령 단위로 본다. 커밋 메시지나 grep 검색어 안의 글자는 검사하지 않는다.
명령 치환 $(...)·`...` 안의 명령은 셸이 실행하므로 따로 본다(따옴표 "..."와 따옴표 없는 heredoc 안 포함). 폴더째 복사·옮기기(cp·mv)는 생길 파일마다 본다.
따옴표 "..." 안의 명령 치환은 바깥 명령에서 자리표(SUBPH, $가 든 낱말)로 바꾼다. 안쪽 따옴표 때문에 바깥 명령을 잘못 끊지 않게 하려는 것이다.
해석하지 못한 명령(따옴표가 맞지 않음 등)은 막는다.
한계: 스크립트 파일 안에서 하는 쓰기, 명령 치환으로 만든 경로(rm "$(printf 경로)" 등)와 펼치지 못한 변수 경로, 꼬인 명령은 보지 못한다. 실수 방지용이다.
예외가 나면 exit 1로 끝나고 protect-hook.py가 쓰기·명령을 막는다(읽기는 지나간다).
"""
import glob, hashlib, json, os, re, shlex, subprocess, sys, unicodedata

ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
sys.dont_write_bytecode = True   # 프로젝트에 __pycache__를 만들지 않는다
import harness_lib  # 쓰기 범위 판정(scope-check.py와 같은 규칙)
UNATTENDED = os.environ.get("HARNESS_UNATTENDED") == "1"
DEV = os.environ.get("HARNESS_DEV") == "1"   # 하네스 자체를 고치는 중(사용자가 터미널에서 켠다): 하네스 파일 확인 창을 띄우지 않는다
ASK = []                                       # 대화형에서 고치려는 하네스 파일. 막지 않고 끝에 사용자 확인 창을 띄운다(main)
with open(os.path.join(ROOT, ".claude/harness.json"), encoding="utf-8") as _f: CONF = json.load(_f)
for _k in ("protected", "app", "scope"):
    if _k not in CONF: raise KeyError(f"harness.json에 {_k}가 없습니다")

def nfc(s): return unicodedata.normalize("NFC", s)

def block(msg):
    sys.stderr.write(f"차단(protect): {msg}\n"); sys.exit(2)

def rel(path, cwd):
    """저장소 루트 기준 상대 경로(NFC). 저장소 밖이면 None."""
    if not path: return None
    p = os.path.expandvars(os.path.expanduser(path))
    if "$" in p: return None          # 펼칠 수 없는 변수 경로는 판정하지 않음(저장소 밖으로 봄)
    if not os.path.isabs(p): p = os.path.join(cwd or ROOT, p)
    p = os.path.normpath(p)
    # 존재하는 가장 가까운 상위 폴더까지 실제 경로로(심볼릭 링크 해소)
    head, tail = p, []
    while head and not os.path.exists(head):
        head, t = os.path.split(head); tail.insert(0, t)
        if not t: break
    real = os.path.normpath(os.path.join(os.path.realpath(head or "/"), *tail))
    real, root = nfc(real), nfc(ROOT)
    if real == root: return ""
    if not real.startswith(root + os.sep): return None
    return real[len(root) + 1:]

def is_env_secret(r):
    b = os.path.basename(r)
    return (b == ".env" or b.startswith(".env.")) and not b.startswith(".env.example")

HARNESS = ("CLAUDE.md", ".claude/settings.json", ".claude/settings.local.json",
           ".claude/harness.json", ".claude/docs/", ".claude/hooks/", ".claude/scripts/", ".claude/agents/", ".claude/prompts/", ".claude/dashboard/",
           ".claude/handoff/_양식.md", ".claude/handoff/_성공기준.md", ".claude/state/.gitignore")   # harness_lib.HARNESS_FILES(팀 방식의 파일 갈래)와 같게 둔다

def ask_harness(r, inside=False):
    """대화형에서 하네스 파일을 고치려 하면 확인 창 목록(ASK)에 넣는다. inside면 r을 지우거나 옮길 때 함께 사라지는 하네스 파일도 본다."""
    if UNATTENDED or DEV or r is None: return
    hs = [nfc(h) for h in HARNESS]
    hit = any(r == h.rstrip("/") or (h.endswith("/") and r.startswith(h)) for h in hs)
    if not hit and inside: hit = any(r == "" or h.startswith(r + "/") for h in hs)
    if hit and (r or ".") not in ASK: ASK.append(r or ".")

USERLOG, APPROVALS, GOALS, SUMMARY = (nfc(x) for x in
    (".claude/handoff/사용자지시.md", ".claude/handoff/승인기록.md", "성공기준.md", "설계_요약.md"))
DESIGN_DOCS = tuple(nfc(x) for x in ("설계.md", "설계_프로젝트구조.md", "설계_요약.md"))
KEEP = tuple(nfc(p).rstrip("/") for p in CONF["protected"])
SCOPE = {k: tuple(nfc(x) for x in v) for k, v in CONF["scope"].items()}
APP = tuple(nfc(x) for x in CONF["app"])
PROFILE = CONF.get("profile", "full")
TEAM = harness_lib.team(ROOT, CONF)   # 팀 방식이 아니면 None: 아래 팀 규칙은 하나도 돌지 않는다
SID = ""                              # 훅에 들어온 세션 번호(main이 넣는다)
_TS = None

def team_state():
    """팀 방식에서 지금 써도 되는 상태인가: (참·거짓, 이유, 작업 정보). 한 번만 판정한다."""
    global _TS
    if _TS is None: _TS = harness_lib.writable_state(ROOT, SID or None, TEAM)
    return _TS

def is_local(r):
    """다른 작업의 개인 기록을 치워 둔 곳(.claude/local/). 팀 방식에서는 읽지도 쓰지도 않는다."""
    return TEAM is not None and r is not None and (r == ".claude/local" or r.startswith(".claude/local/"))

def team_write(r, how):
    """팀 방식의 쓰기 규칙. 걸리면 막는다."""
    c = harness_lib.path_class(r, TEAM, CONF)
    if c == "local": block(f"다른 작업의 개인 기록입니다. 읽지도 쓰지도 않습니다: {r} ({how})")
    ok, why, info = team_state()
    if not ok: block(f"{why} ({how}: {r})")
    if c == "task": block(f"이 파일은 스크립트만 씁니다(task.py): {r} ({how})")
    if r == ".claude/reviews" or r.startswith(".claude/reviews/"): block(f"이 파일은 스크립트만 씁니다(claude-review.py): {r} ({how})")
    if c == "claude": block(f"팀 방식에서는 .claude/ 아래에서 작업 기록(인계·결정·보고서)만 씁니다: {r} ({how})")
    if c != "record":
        ok, why = harness_lib.kind_allows(info["kind"], r, TEAM, CONF)
        if not ok: block(f"{why}: {r} ({how})")
        scope = info["meta"].get("scope") or []
        if not harness_lib.task_scope_ok(r, scope, info["task"], how):
            block(f"작업 범위 밖입니다: {r} ({how}). 범위: {', '.join(scope)}. 넓히려면 사용자가 터미널에서 `task.py scope`를 씁니다")

def team_tree(p, cur_cwd, how):
    """팀 방식: 폴더를 통째로 지우거나 옮길 때, 그 안의 추적 파일마다 쓰기 규칙을 본다(rm -rf .github, git rm -r . 같은 경우)."""
    if not TEAM: return
    r = rel(p, cur_cwd)
    if r is None or not os.path.isdir(os.path.join(ROOT, r)): return
    try: got = subprocess.run(["git", "-C", ROOT, "-c", "core.quotepath=false", "ls-files", "-z", "--", r or "."], capture_output=True, timeout=20).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError): block(f"폴더 안의 파일을 확인하지 못해 막습니다: {p} ({how})")
    for f in got.split("\0"):
        if f: team_write(nfc(f), how)

def covers_local(r):
    """이 폴더를 통째로 뒤지면 .claude/local/(다른 작업의 개인 기록)이 함께 읽히는가"""
    return TEAM is not None and r is not None and (r in ("", ".claude") or is_local(r)) and os.path.isdir(os.path.join(ROOT, ".claude/local"))

GREP_VAL = {"grep": ("efmABCdD", {"--regexp", "--file", "--max-count", "--after-context", "--before-context", "--context", "--include", "--exclude", "--exclude-dir",
                                  "--exclude-from", "--label", "--directories", "--devices", "--binary-files"}),
            "rg": ("efgtTmABCjdEMr", {"--regexp", "--file", "--glob", "--iglob", "--type", "--type-not", "--max-count", "--after-context", "--before-context", "--context", "--threads",
                                      "--max-depth", "--encoding", "--replace", "--max-columns", "--max-filesize", "--sort", "--sortr", "--color", "--colors", "--pre", "--pre-glob",
                                      "--ignore-file", "--type-add", "--type-clear", "--engine", "--path-separator", "--context-separator"}),
            "git": ("efmABC", {"--max-depth", "--threads", "--max-count", "--after-context", "--before-context", "--context"})}

def grep_parse(kind, args):
    """grep·rg·git grep의 인자를 가른다 → (경로 인자, 짧은 옵션 글자, 긴 옵션, {옵션: 값들}). 값을 받는 옵션의 값과 검색어는 경로가 아니다."""
    shorts, longs = GREP_VAL[kind]
    pos, letters, flags, vals, pat, k, n = [], set(), set(), {}, False, 0, len(args)
    while k < n:
        x = args[k]; k += 1
        if x == "--": pos += args[k:]; break
        if x.startswith("--"):
            key, eq, val = x.partition("=")
            flags.add(key)
            if not eq and key in longs and k < n: val, eq = args[k], "="; k += 1
            if eq: vals.setdefault(key, []).append(val)
            if key in ("--regexp", "--file", "--files"): pat = True   # rg --files는 검색어가 없다
        elif x.startswith("-") and len(x) > 1:
            for i, ch in enumerate(x[1:], 1):
                letters.add(ch)
                if ch in shorts:
                    val = x[i + 1:]
                    if not val and k < n: val = args[k]; k += 1
                    vals.setdefault("-" + ch, []).append(val)
                    if ch in "ef": pat = True
                    break
        else: pos.append(x)
    return (pos if pat else pos[1:]), letters, flags, vals

def gpath(x):
    """git 경로의 :/ 표기(저장소 맨 위 기준)를 절대 경로로 푼다. 그 밖의 : 표기는 해석하지 못하므로 막는다."""
    if x.startswith(":/"): return os.path.join(ROOT, x[2:].lstrip("/"))
    if x.startswith(":(top)"): return os.path.join(ROOT, x[6:])
    if x.startswith(":") and len(x) > 1: block(f"git 경로의 : 표기는 해석하지 못해 막습니다. 경로를 그대로 적으세요: {x}")
    return x

def local_args(name, cands, cwd):
    for c in cands:
        if c and is_local(rel(c, cwd)): block(f"다른 작업의 개인 기록입니다. 읽지도 쓰지도 않습니다: {c} ({name})")

def team_reads(name, args, cur_cwd):
    """팀 방식: .claude/local/(다른 작업의 개인 기록)을 읽게 되는 명령을 막는다. 검색어와 옵션 값은 경로로 보지 않는다."""
    if name in ("echo", "printf"): return
    if name in ("grep", "egrep", "fgrep", "rg"):
        paths, letters, flags, vals = grep_parse("rg" if name == "rg" else "grep", args)
        local_args(name, paths + vals.get("-f", []) + vals.get("--file", []), cur_cwd)
        if name == "rg": deep = "u" in letters or bool(flags & {"--no-ignore", "--no-ignore-vcs", "--unrestricted"})
        else:
            deep = bool(letters & {"r", "R"}) or bool(flags & {"--recursive", "--dereference-recursive"}) or "recurse" in vals.get("-d", []) + vals.get("--directories", [])
            if any(v.strip("'\"*/") in ("local", ".claude") for v in vals.get("--exclude-dir", [])): deep = False
        if deep and any(covers_local(rel(a, cur_cwd)) for a in (paths or ["."])): block(f"{LOCAL_MSG} ({name})")
        return
    cands, srcs, prev = [], [], ""
    SKIP = {"tar": ("--exclude",), "rsync": ("--exclude",), "zip": ("-x",)}.get(name, ())                    # 값이 빼는 무늬인 옵션
    DEST = {"tar": ("-C", "--directory", "-f", "--file"), "cp": ("-t", "--target-directory")}.get(name, ())   # 값이 받는 쪽·묶음 파일인 옵션
    for x in args:
        if prev in SKIP: pass                                    # 빼는 무늬는 경로가 아니다
        elif x.startswith("-"):
            if "=" in x and not x.startswith("--exclude"): cands.append(x.split("=", 1)[1])   # --exclude=.claude/local은 빼는 것이다
        else:
            cands.append(x)
            if "=" in x: cands.append(x.split("=", 1)[1])          # dd if=…
            if prev not in DEST: srcs.append(x)
        prev = x
    local_args(name, cands, cur_cwd)
    # 저장소나 .claude를 통째로 복사·묶는 경우(원본 쪽만 본다. 받는 쪽과 푸는 쪽은 읽기가 아니다)
    if name in ("cp", "rsync", "scp", "ditto"): srcs = srcs if name == "cp" and any(a in ("-t", "--target-directory") or a.startswith("--target-directory=") for a in args) else srcs[:-1]
    elif name == "tar": srcs = srcs if any(a == "--create" or (not a.startswith("--") and a.lstrip("-")[:1] and set(a.lstrip("-")) & set("cru") and (a.startswith("-") or a is args[0])) for a in args[:3]) else []
    elif name == "zip": srcs = srcs[1:]                              # 첫 인자는 만들 zip 파일
    else: srcs = []
    if srcs and not any(".claude" in a for k, a in enumerate(args) if a.startswith("--exclude") or (k and args[k - 1] in ("--exclude", "-x"))):
        for a in srcs:
            if covers_local(rel(a, cur_cwd)) and os.path.isdir(os.path.join(cur_cwd or ROOT, a)):
                block(f"다른 작업의 개인 기록(.claude/local/)이 함께 들어갑니다. .claude/local을 빼고(tar·rsync는 --exclude=.claude/local, zip은 -x) 하거나 폴더를 좁히세요 ({name} {a})")

def team_git_reads(sub, rest, cwd):
    """팀 방식: git 명령이 .claude/local/을 읽게 되는 경우(작업 트리 밖 비교·검색인 --no-index, 경로 인자)."""
    if sub in ("commit", "check-ignore"): return                 # -m의 글은 경로가 아니다. check-ignore는 내용을 읽지 않는다
    if sub == "grep":
        paths, letters, flags, vals = grep_parse("git", rest)
        local_args("git grep", paths + vals.get("-f", []), cwd)
        if "--no-index" in flags and "--exclude-standard" not in flags and any(covers_local(rel(a, cwd)) for a in (paths or ["."])): block(f"{LOCAL_MSG} (git grep --no-index)")
        return
    WORD = ("-S", "-G", "--grep", "--author", "--committer", "--format", "--pretty", "--since", "--until", "-m")     # 이 옵션들의 값은 글이지 경로가 아니다
    local_args(f"git {sub}", [x.split("=", 1)[1] if x.startswith("-") and "=" in x else x for k, x in enumerate(rest)
                              if (not x.startswith("-") or "=" in x) and not x.startswith(WORD) and not (k and rest[k - 1] in WORD)], cwd)
    if "--no-index" in rest and any(not x.startswith("-") and covers_local(rel(x, cwd)) and os.path.isdir(os.path.join(cwd or ROOT, x)) for x in rest):
        block(f"{LOCAL_MSG} (git {sub} --no-index)")

WRAP = {"timeout": ("-s", "--signal", "-k", "--kill-after"), "gtimeout": ("-s", "--signal", "-k", "--kill-after"), "nice": ("-n", "--adjustment"),
        "taskpolicy": ("-d", "-g", "-c", "-t", "-l", "-p"), "caffeinate": ("-t", "-w"), "stdbuf": ("-i", "-o", "-e", "--input", "--output", "--error"), "setsid": (), "ionice": ("-c", "-n", "-p"),
        "xargs": ("-I", "-n", "-P", "-L", "-s", "-E", "-d", "-a", "-J", "-R", "-S", "--max-args", "--max-procs", "--delimiter", "--arg-file")}   # 값: 값을 하나 먹는 옵션
FIND_RO = {"cat", "grep", "egrep", "fgrep", "rg", "head", "tail", "wc", "ls", "file", "stat", "echo", "printf", "test", "basename", "dirname", "md5", "md5sum", "shasum",
           "sha256sum", "du", "sort", "diff", "cmp", "nl", "od", "xxd", "strings", "sed", "awk", "readlink", "realpath", "true"}                  # find -exec로 돌려도 쓰지 않는 명령

GITENV = ("GIT_DIR=", "GIT_WORK_TREE=", "GIT_INDEX_FILE=", "GIT_NAMESPACE=", "GIT_CONFIG", "GIT_OBJECT_DIRECTORY=", "GIT_COMMON_DIR=")

LOCAL_MSG = "다른 작업의 개인 기록(.claude/local/)이 함께 읽힙니다. Grep 도구를 쓰거나 --exclude-dir=local을 붙이거나 폴더를 좁히세요"

GIT_READ = {"status", "diff", "log", "show", "blame", "grep", "ls-files", "ls-tree", "cat-file", "rev-parse", "rev-list", "merge-base", "diff-tree",
            "for-each-ref", "show-ref", "describe", "shortlog", "check-ignore", "name-rev", "version", "help", "var"}

def team_git(sub, rest, gopt, cur_cwd, agent):
    """팀 방식에서 세션이 쓰는 Git 명령은 허용 목록만. 브랜치를 옮기거나 합치는 일은 사용자가 터미널에서 한다(task.py)."""
    if any(o in ("-c", "--bare", "--no-replace-objects") or o.startswith(("--git-dir", "--work-tree", "--config-env", "--exec-path", "--namespace")) for o in gopt):
        block("팀 방식에서는 git의 전역 옵션(-c, --git-dir 등)을 쓰지 않습니다")
    pos = [x for x in rest if not x.startswith("-")]
    flags = [x for x in rest if x.startswith("-") and x != "--"]
    if sub in GIT_READ:
        for k, x in enumerate(rest):
            if x.startswith("--output="): check_write(x.split("=", 1)[1], cur_cwd, agent, f"git {sub} --output")
            elif x == "--output" and k + 1 < len(rest): check_write(rest[k + 1], cur_cwd, agent, f"git {sub} --output")
            elif x.startswith("--outp") and "--output".startswith(x.split("=", 1)[0]): block(f"git {sub}의 --output은 줄이지 말고 --output=<파일>로 적으세요")
        return
    if sub in ("add", "mv", "rm", "commit", "push"):
        ok, why, info = team_state()
        if not ok: block(f"{why} (git {sub})")
    if sub == "add": return
    if sub == "rm":                                       # 경로마다의 검사는 아래의 원래 검사가 한다. 여기서는 폴더 안의 파일을 본다
        for x in pos: team_tree(gpath(x), cur_cwd, "git rm")
        return
    if sub == "mv":
        pos = [gpath(x) for x in pos]
        for x in pos: check_write(x, cur_cwd, agent, "git mv")
        if len(pos) >= 2:
            for x in landing(pos[:-1], pos[-1], cur_cwd): check_write(x, cur_cwd, agent, "git mv")
        for x in pos[:-1]:
            inside = protected_inside(rel(x, cur_cwd))
            if inside: block(f"이 폴더를 옮기면 보호 파일이 함께 사라집니다: {inside} (git mv {x})")
            team_tree(x, cur_cwd, "git mv")
        return
    if sub == "commit":
        skip, amend = False, False
        for x in rest:                                    # -m 등의 값은 옵션이 아니다
            if skip: skip = False
            elif x in ("-m", "--message", "-F", "--file", "-C", "-c", "--author", "--date", "-t", "--template"): skip = True
            elif len(x) >= 4 and x.startswith("--") and "--amend".startswith(x): amend = True
        if amend: block("팀 방식에서는 커밋을 고쳐 쓰지 않습니다(git commit --amend). 새 커밋으로 남기세요")
        return
    if sub == "push":
        cur = team_state()[2].get("branch", "")
        if any(f not in ("-u", "--set-upstream", "-n", "--dry-run", "-q", "--quiet", "-v", "--verbose") for f in flags) or pos not in ([], ["origin"], ["origin", cur], ["origin", "HEAD"]):
            block(f"팀 방식에서는 지금 브랜치만 올립니다: git push -u origin {cur}. 그 밖의 push(강제·삭제·다른 브랜치)는 사용자가 터미널에서 합니다")
        return
    if sub == "fetch":
        if any(f not in ("-q", "--quiet", "-v", "--verbose", "-n", "--dry-run", "--all", "--no-tags") for f in flags) or len(pos) > 2 or any(":" in x or x.startswith("+") for x in pos):
            block("팀 방식에서는 git fetch를 기본 꼴로만 씁니다: git fetch origin")
        return
    if sub == "branch" and all(x in ("-a", "--all", "-r", "--remotes", "-v", "-vv", "--show-current", "--list", "-l") for x in rest): return
    if sub == "remote" and rest in ([], ["-v"]): return
    if sub == "config" and len(rest) == 2 and rest[0] == "--get": return
    if sub == "stash" and rest[:1] in (["list"], ["show"]): return
    if sub == "restore" and flags and all(o in ("--staged", "-S") for o in flags): return   # 스테이징 취소(-- 는 flags에 없다)
    if sub == "archive":
        for k, x in enumerate(rest):
            if x in ("-o", "--output") and k + 1 < len(rest): check_write(rest[k + 1], cur_cwd, agent, "git archive")
            elif x.startswith("--output="): check_write(x.split("=", 1)[1], cur_cwd, agent, "git archive")
            elif x.startswith("-o") and len(x) > 2: check_write(x[2:], cur_cwd, agent, "git archive")
        return
    block(f"팀 방식에서 Claude 세션은 git {sub}을(를) 하지 않습니다. 이 명령은 사용자가 터미널에서 합니다(브랜치를 만들고 옮기고 합치는 일은 .claude/scripts/task.py)")

def canon(s):
    """'성공기준', '관문 0'처럼 쳐도 같은 이름으로 본다."""
    k = re.sub(r"관문([0-3])", lambda m: "관문" + "⓪①②③"[int(m.group(1))], re.sub(r"\s+", "", unicodedata.normalize("NFC", s)))
    return {x.replace(" ", ""): x for x in ("관문 ⓪", "설계 확인", "관문 ①", "관문 ②", "관문 ③", "성공 기준")}.get(k, unicodedata.normalize("NFC", s).strip())

def approvals():
    """승인기록.md의 줄: - 시각 | 이름 | 승인 또는 취소 | 요약 해시 | 세션. 훅(record-user.py)만 쓴다."""
    out = {}
    try:
        with open(os.path.join(ROOT, APPROVALS), encoding="utf-8") as f: lines = f.read().splitlines()
    except FileNotFoundError: return out
    for x in lines:
        c = [y.strip() for y in x.lstrip("- ").split("|")]
        if x.startswith("- ") and len(c) >= 4: out[canon(c[1])] = (c[2], c[3])
    return out

def sha(r):
    try:
        with open(os.path.join(ROOT, r), "rb") as f: return hashlib.sha256(f.read()).hexdigest()[:16]
    except FileNotFoundError: return "없음"

def protected(r):
    if r is None: return None
    for k in KEEP:
        if r == k or r.startswith(k + "/"): return f"원본 자료 {k}"
    if is_env_secret(r): return "비밀 정보 파일(.env)"
    if r == USERLOG: return "사용자 지시 기록(훅과 사용자만 씀)"
    if r == APPROVALS: return "승인 기록(훅만 씀)"
    if r == GOALS and approvals().get("성공 기준", ("",))[0] == "승인": return "승인된 성공 기준(더 고치지 않음)"
    if UNATTENDED and any(r == h or (h.endswith("/") and r.startswith(h)) for h in map(nfc, HARNESS)):
        return "하네스 파일(무인 실행 중에는 수정 금지)"
    return None

def is_app(r): return harness_lib.app_match(r, APP)

def merging_base():
    """팀 방식: origin/<base>를 병합하다 충돌로 멈춘 상태이고, 작업 트리의 설계_요약.md가 base의 것(승인된 것)과 같은가."""
    try:
        if not harness_lib.merging(ROOT) or not team_state()[0]: return False
        g = lambda *a: subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True, timeout=20).stdout.strip()
        ob = f"origin/{TEAM['base']}"
        if not g("rev-parse", "-q", "--verify", "MERGE_HEAD") or g("rev-parse", "-q", "--verify", "MERGE_HEAD") != g("rev-parse", "-q", "--verify", ob + "^{commit}"): return False
        return any(n == "설계 확인" and h and h == sha(SUMMARY) for n, h in harness_lib.base_approvals(ROOT, TEAM, team_state()[2].get("kind"), ob))
    except Exception:
        return False

def design_closed():
    """설계 문서를 아직 쓰면 안 되는 이유. 써도 되면 None."""
    ap = approvals()
    if ap.get("관문 ⓪", ("", ""))[0] == "승인" or ap.get("문제 확정", ("", ""))[0] == "승인":
        return None
    if TEAM: return f"아직 요구사항이 {TEAM['base']}에 없습니다(관문 ⓪). 요구사항 PR이 merge된 뒤 사용자가 터미널에서 `task.py sync`를 실행해야 설계 문서를 쓸 수 있습니다"
    return '아직 관문 ⓪(문제 확정) 승인 전입니다. 사용자가 첫 줄에 "관문 ⓪ 승인"이라고 쳐야 설계 문서를 쓸 수 있습니다'

def app_closed():
    """앱 코드를 아직 쓰면 안 되는 이유. 써도 되면 None."""
    st, h = approvals().get("설계 확인", ("", ""))
    if TEAM:
        if st == "승인" and h == sha(SUMMARY): return None
        if merging_base(): return None               # task.py sync의 병합이 충돌로 멈춘 동안: 새 설계는 이미 base의 것이다(승인 기록은 충돌을 푼 뒤 sync가 적는다)
        return f"설계가 아직 {TEAM['base']}에 없거나, 받아 온 뒤에 {TEAM['base']}의 설계_요약.md가 바뀌었습니다(설계 확인). 설계 PR이 merge된 뒤 사용자가 터미널에서 `task.py sync`를 실행해야 앱 코드를 쓸 수 있습니다"
    if st == "취소": return "요구가 바뀌었다고 하셨습니다. 바뀌는 곳을 보여 주고 다시 승인받으세요"
    if st != "승인": return '아직 설계 확인 승인 전입니다. 사용자가 첫 줄에 "설계 확인 승인"이라고 쳐야 앱 코드를 쓸 수 있습니다'
    if h != sha(SUMMARY): return "승인한 뒤에 설계_요약.md가 바뀌었습니다. 바뀐 부분을 보여 주고 다시 승인받으세요"
    return None

FIXED = KEEP + (USERLOG, APPROVALS, GOALS)

def protected_inside(r):
    """r을 통째로 지우거나 옮기면 함께 사라지는 보호 파일."""
    if r is None: return None
    pre = r + "/" if r else ""
    for f in FIXED + (tuple(h.rstrip("/") for h in HARNESS) if UNATTENDED else ()):
        if nfc(f) == r or nfc(f).startswith(pre): return f
    top = os.path.join(ROOT, r)
    if os.path.isdir(top):
        for d, ds, fs in os.walk(top):
            ds[:] = [x for x in ds if x not in {".git", *CONF.get("ignore", [])}]
            for f in fs:
                if is_env_secret(f): return os.path.relpath(os.path.join(d, f), ROOT)
    return None

def in_scope(agent, r, how=""): return harness_lib.scope_ok(agent, r, SCOPE, APP, how)

def check_write(path, cwd, agent, how):
    r = rel(path, cwd)
    why = protected(r)
    if why: block(f"{why}: {r} ({how})")
    if TEAM and r is not None: team_write(r, how)
    if not in_scope(agent, r, how):
        block(f"{agent}의 쓰기 범위 밖입니다: {r} ({how}). {harness_lib.scope_desc(agent, SCOPE)}")
    ask_harness(r)
    if PROFILE != "lite":
        if r in DESIGN_DOCS:
            why = design_closed()
            if why: block(f"{why}: {r} ({how})")
        if is_app(r):
            why = app_closed()
            if why: block(f"{why}: {r} ({how})")

# ---------- Bash 해석 ----------
SUBPH = "$SUBST_"   # 따옴표 안 명령 치환의 자리표. $가 있어 rel()이 경로로 판정하지 않는다(치환 결과를 모르는 것은 전과 같다)
DELIM = re.compile(r"<<(-?)[ \t]*(?:'([A-Za-z_][^'\n]*)'|\"([A-Za-z_][^\"\n]*)\"|(\\?)([A-Za-z_][A-Za-z0-9_.-]*))")

def clean(cmd, subs=None, init=None):
    """heredoc 본문과 주석을 지우고 줄 잇기(역슬래시+줄바꿈)를 붙인다(다른 줄바꿈은 둔다). 따옴표·$(...) 상태를 여러 줄에 걸쳐 따라간다.
    주석은 따옴표 밖에서 낱말 처음에 오는 #부터 줄 끝까지다. heredoc은 끝 줄(정확히 같은 줄)을 찾았을 때만 본문을 지운다(못 찾으면 명령으로 본다).
    subs에는 셸이 실행하는 명령 치환 $(...)·`...`의 안쪽 글을 모은다(따옴표 "..." 안, 따옴표 없는 heredoc 본문 안 포함). check_bash가 따로 검사한다."""
    out, st, starts, pend, i, n = [], list(init or []), [], [], 0, len(cmd)
    marks = []   # $( 마다 (out의 위치, 따옴표 안에서 열렸는지)
    note = (lambda s: subs.append(s)) if subs is not None else (lambda s: None)
    while i < n:
        c, top = cmd[i], (st[-1] if st else "(")
        if top == "'":
            out.append(c); i += 1
            if c == "'": st.pop()
            continue
        if top == "$'":
            if c == "\\" and i + 1 < n: out.append(cmd[i:i + 2]); i += 2; continue
            out.append(c); i += 1
            if c == "'": st.pop()
            continue
        if c == "\\" and cmd.startswith("\n", i + 1): i += 2; continue          # 줄 잇기
        if c == "`":                                                            # `...` 명령 치환
            k = i + 1
            while k < n and cmd[k] != "`": k += 2 if cmd[k] == "\\" else 1
            note(cmd[i + 1:k]); out.append(SUBPH if top in ('"', "H") else cmd[i:k + 1]); i = k + 1; continue
        if cmd.startswith("$(", i):
            marks.append((len(out), top in ('"', "H"))); out.append("$("); st.append("$("); starts.append(i + 2); i += 2; continue
        if top in ('"', "H"):                                                   # H = 따옴표 없는 heredoc 본문
            if c == "\\" and i + 1 < n: out.append(cmd[i:i + 2]); i += 2; continue
            out.append(c); i += 1
            if c == '"' and top == '"': st.pop()
            continue
        # 명령 자리 (맨 바깥, (...), $(...))
        if c == "\\" and i + 1 < n: out.append(cmd[i:i + 2]); i += 2; continue
        if cmd.startswith("$'", i): out.append("$'"); st.append("$'"); i += 2; continue
        if c in "'\"": out.append(c); st.append(c); i += 1; continue
        if c == "(": out.append(c); st.append("("); i += 1; continue
        if c == ")":
            out.append(c); i += 1
            if st and st[-1] in ("(", "$("):
                if st.pop() == "$(":
                    note(cmd[starts.pop():i - 1])
                    at, quoted = marks.pop()
                    if quoted: del out[at:]; out.append(SUBPH)
            continue
        if c == "#" and (i == 0 or cmd[i - 1] in " \t\n;&|()<>"):
            k = cmd.find("\n", i); i = n if k < 0 else k; continue
        if cmd.startswith("<<<", i): out.append("<<<"); i += 3; continue       # here-string은 heredoc이 아니다
        if cmd.startswith("<<", i):
            m = DELIM.match(cmd, i)
            if m:
                quoted = bool(m.group(2) or m.group(3) or m.group(4))
                pend.append((m.group(1) == "-", m.group(2) or m.group(3) or m.group(5), quoted)); out.append(m.group(0)); i = m.end(); continue
        if c == "\n" and pend:
            out.append(c); i += 1
            for tabs, word, quoted in pend:
                k, found = i, False
                while k < n:
                    e = cmd.find("\n", k); line = cmd[k:n if e < 0 else e]
                    if (line.lstrip("\t") if tabs else line) == word: found = True; break
                    k = n if e < 0 else e + 1
                if found:
                    if not quoted: clean(cmd[i:k], subs, ["H"])                  # 따옴표 없는 heredoc 본문의 $(...)는 실행된다
                    e = cmd.find("\n", k); i = n if e < 0 else e + 1
            pend = []
            continue
        out.append(c); i += 1
    return "".join(out)

SEPS = {";", "&&", "||", "|", "&", "\n", "|&", ";;"}
REDIR = {">", ">>", ">|", "&>", "&>>", "1>", "2>", "1>>", "2>>"}

def tokenize(cmd, subs=None):
    lex = shlex.shlex(clean(cmd, subs).replace("\n", " ; "), posix=True, punctuation_chars=";&|<>")
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        return list(lex)
    except ValueError:
        return None

def segments(tokens):
    seg = []
    for t in tokens:
        if t in SEPS:
            if seg: yield seg
            seg = []
        else:
            seg.append(t)
    if seg: yield seg

ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
KEYWORDS = {"do", "then", "else", "if", "elif", "while", "until", "!", "{", "(", "time", "command", "sudo"}

def subst(tokens):
    """같은 명령 안의 단순 대입(p=값)만 펼친다. $(...)나 for의 변수는 펼치지 못한다(한계)."""
    vals, out, head = {}, [], True
    for t in tokens:
        t = re.sub(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?", lambda m: vals.get(m.group(1), m.group(0)), t)
        if t in SEPS: head = True
        elif head and t in ("export", "local", "readonly") or t in KEYWORDS: pass
        elif head and ASSIGN.match(t):
            k, v = t.split("=", 1); vals[k] = v
        else: head = False
        out.append(t)
    return out
PRINTERS = {"cat", "head", "tail", "less", "more", "grep", "egrep", "rg", "awk", "bat", "strings", "xxd", "od", "nl", "diff"}
WRITERS = {"rm", "mv", "cp", "tee", "truncate", "touch", "mkdir", "ln", "install", "dd", "rmdir", "unlink", "chmod"}

DOCKERS = {"docker", "docker-compose", "podman", "podman-compose"}
# docker·podman·compose의 하위 명령. 전역 옵션의 값(소켓 주소 등)은 이 목록에 없으므로 건너뛴다
SUBS = set("""attach build builder buildx commit compose config container context cp create diff down events exec export generate healthcheck
 history image images import info init inspect kill kube load login logout logs ls machine manifest network node pause play plugin pod port
 ps pull push restart rm rmi run save scale search secret service stack start stats stop swarm system tag top trust unpause up update
 version volume wait watch alpha""".split())

# 값을 받는 전역 옵션(docker·podman·compose). 값이 run 같은 하위 명령 이름이어도 하위 명령으로 보지 않는다
VALOPT = set("""-c --context -H --host --config -l --log-level --tlscacert --tlscert --tlskey --url --connection --identity --root --runroot
 --storage-driver --storage-opt --cgroup-manager --events-backend --network-cmd-path --module --ssh --tmpdir --volumepath --imagestore
 --runtime --conmon --hooks-dir --registries-conf -p --project-name -f --file --env-file --project-directory --profile --ansi --parallel
 --progress""".split())

def sub_of(args):
    """전역 옵션과 그 값을 건너뛴 (하위 명령, 나머지). 모르는 옵션의 값(낱말)은 하위 명령 목록에 없으면 건너뛴다."""
    skip = False
    for k, x in enumerate(args):
        if skip: skip = False; continue
        if x in VALOPT: skip = True; continue
        if x.startswith("-"): continue
        if x in SUBS: return x, list(args[k + 1:])
    return "", []

def volume_kill(name, args):
    """볼륨을 지우는 docker·podman·compose 명령이면 그 이름. exec·run 뒤의 인자는 보지 않는다(하위 명령 자리로만 판정)."""
    sub, rest = sub_of(args)
    compose = name.endswith("-compose")
    if not compose and sub == "compose": compose = True; sub, rest = sub_of(rest)
    vflag = lambda xs: any(x in ("-v", "--volumes") or x.startswith("--volumes=") or re.fullmatch(r"-[A-Za-z]*v[A-Za-z]*", x) for x in xs)
    if compose: return f"compose {sub} -v" if sub in ("down", "rm") and vflag(rest) else None
    if sub == "container": sub, rest = sub_of(rest)
    if sub == "rm" and vflag(rest): return "rm -v (컨테이너의 익명 볼륨도 지움)"
    if sub == "volume":
        v = next((x for x in rest if not x.startswith("-")), "")
        return f"volume {v}" if v in ("rm", "remove", "prune") else None
    if sub == "system" and rest[:1] == ["prune"] and any(x == "--volumes" or x.startswith("--volumes=") for x in rest): return "system prune --volumes"
    if sub == "system" and rest[:1] == ["reset"]: return "system reset (볼륨까지 모두 지움)"
    return None

def landing(srcs, dest, cwd, cap=20000):
    """cp·mv가 실제로 쓰게 될 파일 경로(절대 경로). 폴더를 통째로 복사하면 안의 파일마다, 대상이 폴더면 그 안의 이름으로.
    cap개를 넘으면 다 보지 못한 것이므로 막는다(조용히 통과시키지 않음)."""
    absp = lambda x: os.path.normpath(os.path.join(cwd or ROOT, os.path.expanduser(x)))
    d, out = absp(dest), []
    multi = len(srcs) > 1 or dest.endswith("/") or os.path.isdir(d)
    for s in srcs:
        if "$" in s: continue
        for sp in (glob.glob(absp(s)) if any(ch in s for ch in "*?[") else [absp(s)]):
            if not os.path.exists(sp): continue
            names = [""] if s.rstrip("/").endswith("/.") or s == "." else [os.path.basename(sp)] + ([""] if s.endswith("/") else [])
            for nm in names:
                base = os.path.join(d, nm) if multi and nm else d
                if os.path.isdir(sp):
                    for dd, ds, fs in os.walk(sp, followlinks=True):
                        ds[:] = [x for x in ds if x != ".git"]
                        for f in fs:
                            out.append(os.path.join(base, os.path.relpath(os.path.join(dd, f), sp)))
                            if len(out) >= cap: block(f"복사·옮길 파일이 {cap}개를 넘어 다 보지 못했습니다: {s}. 폴더를 나눠서 하세요")
                else: out.append(os.path.join(d, os.path.basename(sp)) if multi else d)
    return out

def check_bash(cmd, cwd, agent, depth=0):
    subs = []
    tokens = tokenize(cmd, subs)
    if tokens is None:  # 따옴표가 안 닫힌 등: 무엇을 하는지 모르므로 막는다
        block("명령을 해석하지 못했습니다(따옴표가 맞지 않음). 주석의 따옴표를 빼거나 명령을 나눠서 다시 치세요")
    cur_cwd, seen = cwd, [cwd]
    stack = []                                   # (명령 ...) 묶음: 안에서 한 cd는 밖에 남지 않는다
    for seg in segments(subst(tokens)):
        seg = list(seg)
        while seg and seg[0].startswith("("):
            stack.append(cur_cwd); seg[0] = seg[0][1:]
            if not seg[0]: seg.pop(0)
        closes = 0
        while seg and stack and closes < len(stack) and seg[-1].endswith(")") and seg[-1].count(")") > seg[-1].count("("):
            closes += 1; seg[-1] = seg[-1][:-1]
            if not seg[-1]: seg.pop()
        cur_cwd = check_segment(seg, cur_cwd, agent); seen.append(cur_cwd)
        for _ in range(closes): cur_cwd = stack.pop()
    if depth < 4:                                # 명령 치환 안의 명령도 같은 검사를 받는다. 어느 cd 뒤에서 도는지 모르므로 지나간 폴더마다 본다
        for s in subs:
            if s.strip():
                for c in dict.fromkeys(seen): check_bash(s, c, agent, depth + 1)

def check_segment(seg, cur_cwd, agent):
    # 리다이렉트 대상 (seg 어디에 있든)
    words = []
    i = 0
    while i < len(seg):
        t = seg[i]
        if t in REDIR or (t.endswith(">") and t.rstrip(">").isdigit()):
            if i + 1 < len(seg): check_write(seg[i + 1], cur_cwd, agent, "리다이렉트")
            i += 2; continue
        if t in ("<", "<<", "<<<"):
            r = rel(seg[i + 1], cur_cwd) if t == "<" and i + 1 < len(seg) else None
            if r is not None and is_env_secret(r): block(f".env를 입력으로 넣지 않습니다(값이 로그에 남음): {r}")
            if is_local(r): block(f"다른 작업의 개인 기록입니다. 읽지 않습니다: {r}")
            i += 2; continue
        words.append(t); i += 1
    assigns = []
    while words and (ASSIGN.match(words[0]) or words[0] in KEYWORDS):
        w = words.pop(0)
        if ASSIGN.match(w): assigns.append(w)
    if not words: return cur_cwd
    name = os.path.basename(words[0])
    args = words[1:]
    if name in ("env", "exec", "nohup"):             # 다른 명령을 대신 돌려 주는 명령: 벗겨 내고 안의 명령을 같은 검사에 넣는다(env git switch main)
        rest, k, icwd = list(args), 0, cur_cwd
        chdir = lambda d: os.path.normpath(os.path.join(icwd or ROOT, os.path.expanduser(d)))
        while k < len(rest):
            x = rest[k]
            if name == "env" and ASSIGN.match(x): assigns.append(x); k += 1
            elif x == "--": k += 1; break
            elif name == "env" and len(x) > 2 and x[:2] in ("-u", "-P") and not x.startswith("--"): k += 1          # 값을 붙여 쓴 꼴(-uNAME)
            elif name == "env" and (x.startswith("--split-string") or re.fullmatch(r"-[A-Za-z0]*S.*", x)): block("env -S(--split-string)는 쓰지 않습니다. 명령을 그대로 적으세요")
            elif name == "env" and x in ("-C", "--chdir") and k + 1 < len(rest): icwd = chdir(rest[k + 1]); k += 2
            elif name == "env" and x.startswith("--chdir="): icwd = chdir(x.split("=", 1)[1]); k += 1
            elif x.startswith("-"): k += 2 if (name == "env" and x in ("-u", "--unset", "-P")) or (name == "exec" and x == "-a") else 1
            else: break
        if rest[k:]:                                 # 안의 명령이 모든 검사를 받았다(바깥 이름으로 다시 보지 않는다)
            if is_local(rel(icwd or ROOT, None)): block("다른 작업의 개인 기록입니다. 읽지도 쓰지도 않습니다: .claude/local (env -C)")
            check_segment(assigns + rest[k:], icwd, agent); return cur_cwd
    if name in WRAP:                                 # timeout 5 git …, nice -n 15 …, taskpolicy -b …, xargs …: 앞의 것을 벗기고 안의 명령을 본다
        rest, k = list(args), 0
        while k < len(rest) and rest[k].startswith("-") and rest[k] != "--": k += 2 if rest[k] in WRAP[name] else 1
        if k < len(rest) and rest[k] == "--": k += 1
        if name in ("timeout", "gtimeout") and k < len(rest): k += 1      # 시간
        if rest[k:]:
            check_segment(assigns + rest[k:], cur_cwd, agent)
            if name == "xargs" and TEAM: team_reads(name, rest[:k], cur_cwd)   # xargs 자신의 인자(-a 파일)만 더 본다
            return cur_cwd
    if name in ("bash", "sh", "zsh", "dash", "ksh"):  # sh -c '명령': 안의 글을 같은 검사에 넣는다(스크립트 파일은 보지 못한다. 알려진 한계)
        k = 0
        while k < len(args):
            x = args[k]
            if x in ("--rcfile", "--init-file"): k += 2; continue
            if x.startswith("--"): k += 1; continue
            if not (x.startswith("-") or x.startswith("+")) or len(x) < 2: break
            if "c" in x[1:] and x.startswith("-"):
                k += 2 if x[-1] in "oO" else 1           # -co 꼴: o의 값이 먼저 온다
                if k < len(args): check_bash(args[k], cur_cwd, agent, 1)
                break
            k += 2 if x[-1] in "oO" else 1               # -o pipefail, -euo pipefail, +O extglob: 값을 하나 먹는다
    if name == "eval" and args:
        check_bash(" ".join(args), cur_cwd, agent, 1); return cur_cwd
    if TEAM and ((name == "git" and any(a.startswith(GITENV) for a in assigns)) or (name in ("export", "declare", "typeset", "readonly") and any(a.startswith(GITENV) for a in args))):
        block("팀 방식에서는 git에 GIT_DIR·GIT_WORK_TREE 같은 환경변수를 주지 않습니다")
    if TEAM and name != "git": team_reads(name, args, cur_cwd)   # .claude/local/을 읽게 되는 명령(git은 아래에서 하위 명령을 알고 나서 본다)
    low = " ".join(words).lower()

    if name == "cd" and args:
        nxt = args[0] if os.path.isabs(args[0]) else os.path.join(cur_cwd or ROOT, args[0])
        return os.path.normpath(os.path.expanduser(nxt))

    # 승인을 적는 스크립트(Antigravity용 agy-bridge.py, 사용자 터미널용 approve.py)는 Claude 세션이 실행하지 못한다(자체 승인 방지)
    #   직접 실행(.claude/scripts/approve.py, ./…, 절대 경로)과 실행기를 거친 실행(python3 [-I] …, python …, bash … 등)을 모두 막는다
    SELF = ("agy-bridge.py", "approve.py")
    hit = name if name in SELF else next((os.path.basename(x) for x in args if os.path.basename(x) in SELF), "") \
        if name in ("bash", "sh", "zsh", "dash", "source", ".", "env", "exec") or re.match(r"python[0-9.]*$", name) else ""
    if hit:
        block(f"{hit}는 사용자와 외부 오케스트레이터(Antigravity) 전용입니다. Claude 세션은 실행할 수 없습니다(자체 승인 방지)")

    # 팀 방식: 작업을 만들고 옮기고 끝내는 task.py는 사용자가 터미널에서 실행한다. 세션은 목록(list)만 본다
    if TEAM:
        toks = [name] + args if name == "task.py" else args if name in ("bash", "sh", "zsh", "dash", "source", ".", "env", "exec") or re.match(r"python[0-9.]*$", name) else []
        at = next((k for k, x in enumerate(toks) if os.path.basename(x) == "task.py"), -1)
        if at >= 0 and toks[at + 1:at + 2] != ["list"]:
            block("task.py는 사용자가 터미널에서 실행합니다(작업 시작·옮기기·맞추기·끝내기). Claude 세션은 `task.py list`만 실행할 수 있습니다")

    # DB 통째 삭제
    if re.search(r"drop\s+(database|schema)\b", low) or "flywayclean" in low.replace(" ", ""):
        block(f"DB를 지우는 명령입니다: {' '.join(words)}")
    if name in DOCKERS:
        why = volume_kill(name, args)
        if why: block(f"DB 볼륨을 지우는 명령입니다({why}). 같은 결과를 내는 다른 명령으로도 하지 말고, 사용자에게 `!`로 직접 쳐 달라고 하세요")

    if name == "git":
        a, gopt, gcwd = list(args), [], cur_cwd
        while a and a[0].startswith("-"):              # git -C dir / -c k=v
            opt = a.pop(0); gopt.append(opt)
            if opt in ("-C", "-c") and a:
                val = a.pop(0)
                if opt == "-C": gcwd = os.path.normpath(os.path.join(gcwd or ROOT, os.path.expanduser(val)))
        if not a: return cur_cwd
        sub, rest = a[0], a[1:]
        if TEAM: team_git_reads(sub, rest, gcwd)
        if TEAM and any(o.startswith(("--git-dir", "--work-tree", "--namespace")) for o in gopt):   # -C가 어디를 가리키든: 이 저장소를 밖에서 다루는 길
            block("팀 방식에서는 git의 --git-dir·--work-tree 옵션을 쓰지 않습니다")
        if TEAM and rel(gcwd or ROOT, None) is not None:   # 이 저장소 안에서 도는 git만 본다
            team_git(sub, rest, gopt, gcwd, agent)
        if sub == "stash" and (not rest or rest[0] not in ("list", "show")):
            block("git stash는 커밋 안 된 작업을 치웁니다. 사용자 확인 없이 쓰지 않습니다")
        if sub == "clean" and not any(x in ("-n", "--dry-run") for x in rest):
            block("git clean은 추적 안 된 파일을 지웁니다")
        if sub == "reset" and "--hard" in rest:
            block("git reset --hard는 작업을 지웁니다")
        if sub == "restore":
            opts = [x for x in rest if x.startswith("-") and x != "--"]
            if not (opts and all(o in ("--staged", "-S") for o in opts)):   # --staged만이면 스테이징 취소라 안전
                block("git restore는 커밋 안 된 수정을 버립니다. 사용자 확인 없이 쓰지 않습니다")
        if sub == "checkout":
            ops = [x for x in rest if not x.startswith("-")]
            if "--" in rest or any(p in (".", ":/", "*") or os.path.exists(os.path.join(cur_cwd or ROOT, p)) for p in ops):
                block("git checkout으로 파일을 되돌리면 커밋 안 된 수정이 사라집니다. 브랜치 이동·생성만 허용")
        if sub == "push" and any(x in ("-f", "--force", "--force-with-lease") or x.startswith("--force") for x in rest):
            block("강제 push는 하지 않습니다")
        if agent and sub in ("commit", "merge", "rebase", "pull", "am", "apply", "cherry-pick", "revert", "push", "reset", "tag", "switch", "branch"):
            if not (sub == "branch" and (not rest or rest[0] in ("--list", "-l", "-a", "-r", "--show-current"))):
                block(f"서브에이전트({agent})는 git {sub}을 하지 않습니다. Git은 메인 세션이 합니다")
        if sub == "rm":                                  # 경로는 git이 도는 폴더(-C) 기준이다
            for p in rest:
                if p.startswith("-"): continue
                p = gpath(p)
                check_write(p, gcwd, agent, "git rm")
                inside = protected_inside(rel(p, gcwd))
                if inside: block(f"이 폴더를 지우면 보호 파일이 함께 사라집니다: {inside} (git rm {p})")
        return cur_cwd

    # python -c / perl -e 안에서 보호 경로를 여는 경우 (글자 검사, 실수 방지용)
    if re.match(r"python[0-9.]*$|perl$|node$|ruby$", name) and any(x in ("-c", "-e") for x in args):
        code = " ".join(args)
        if re.search(r"(open\([^)]*,\s*['\"][wax+]|\.write|write_text|write_bytes|unlink|remove|rmtree|rename|truncate)", code) and \
           (re.search(r"(\.env\b(?!\.example)|사용자지시|승인기록)", nfc(code)) or any(k in nfc(code) for k in KEEP)):
            block("인라인 코드가 보호 경로를 쓰거나 지우는 것으로 보입니다")

    # .env 내용 출력
    if name in PRINTERS or (name == "sed" and not any(x.startswith("-i") for x in args)):
        for p in args:
            r = rel(p, cur_cwd)
            if r is not None and is_env_secret(r):
                block(f".env 내용을 출력하지 않습니다(실행 로그에 비밀번호가 남음): {r}")

    # 환경변수 전체 출력 (.env를 불러온 뒤면 비밀번호가 로그에 남음)
    if (name in ("env", "printenv") and not [x for x in args if not x.startswith("-") and "=" not in x]) \
       or (name in ("export", "declare", "typeset") and any(x in ("-p", "-x", "-px") for x in args) and len(args) <= 1) \
       or (name == "set" and not args):
        block('환경변수 전체를 출력하지 않습니다(비밀번호가 로그에 남음). 설정 여부만 보세요: [ -n "$DB_URL" ] && echo 설정됨')
    SECRET = re.compile(r"(PASS|SECRET|TOKEN|KEY)", re.I)
    if (name == "printenv" and any(SECRET.search(x) for x in args)) or \
       (name in ("echo", "printf") and any(re.search(r"\$\{?[A-Za-z0-9_]*(PASS|SECRET|TOKEN|KEY)", x, re.I) for x in args)):
        block('비밀 값은 출력하지 않습니다. 설정 여부만 보세요: [ -n "$DB_PASSWORD" ] && echo 설정됨')

    # 파일을 바꾸는 명령
    targets = []
    if name in ("sed", "perl") and any(x.startswith("-i") or x in ("-pi", "-pie") for x in args):
        ops, skip, has_expr = [], False, False
        for x in args:
            if skip: skip = False; continue
            if x in ("-e", "-f", "--expression", "--file"): skip = True; has_expr = True; continue
            if x.startswith("-"):
                if name == "perl" and x.endswith("e") and not x.startswith("-i"): skip = True; has_expr = True
                continue
            if x: ops.append(x)                          # macOS `sed -i ''`의 빈 인자는 건너뜀
        targets = ops if has_expr else ops[1:]           # -e가 없으면 첫 인자는 식
    elif name == "find" and any(x in ("-delete", "-exec", "-execdir", "-ok", "-okdir") for x in args):
        targets = []
        for x in args:
            if x.startswith("-") or x in ("(", "!"): break
            targets.append(x)
        if "-delete" not in args:                        # -exec 뒤의 명령이 모두 읽기만 하면 시작 폴더를 쓰기 대상으로 보지 않는다(find . -exec grep …)
            inner, k = [], 0
            while k < len(args):
                if args[k] in ("-exec", "-execdir", "-ok", "-okdir"):
                    e = next((j for j in range(k + 1, len(args)) if args[j] in (";", "\\;", "+")), len(args))
                    inner.append(args[k + 1:e]); k = e
                k += 1
            if inner and all(c and os.path.basename(c[0]) in FIND_RO and not (os.path.basename(c[0]) == "sed" and any(a.startswith("-i") for a in c)) for c in inner):
                for c in inner:                          # 안의 명령은 시작 폴더를 인자로 받은 것으로 보고 읽기 규칙(.env 등)을 본다
                    for s in (targets or ["."]): check_segment([s if a == "{}" else a for a in c], cur_cwd, agent)
                targets = []
    elif name == "tar" and any("x" in x.lstrip("-") for x in args[:1]) or (name == "tar" and "-x" in args):
        targets = [args[k + 1] for k, x in enumerate(args) if x in ("-C", "--directory") and k + 1 < len(args)] or [cur_cwd or ROOT]
    elif name == "unzip" and not any(x in ("-l", "-t", "-v", "-Z", "-Z1", "-p") for x in args):
        targets = [args[k + 1] for k, x in enumerate(args) if x == "-d" and k + 1 < len(args)] or [cur_cwd or ROOT]
    elif name == "cp" or name == "install" or name == "ln":
        ops = [x for x in args if not x.startswith("-")]
        targets = ops[-1:]                               # 원본에서 복사(읽기)는 허용
    elif name == "dd":
        targets = [x[3:] for x in args if x.startswith("of=")]
    elif name in WRITERS:
        targets = [x for x in args if not x.startswith("-")]
        if name == "chmod": targets = targets[1:]
    for p in targets:
        check_write(p, cur_cwd, agent, name)
    if name in ("cp", "mv"):                         # 폴더째 복사·옮기기: 실제로 생길 파일마다 본다
        ops = [x for x in args if not x.startswith("-")]
        if len(ops) >= 2:
            for p in landing(ops[:-1], ops[-1], cur_cwd): check_write(p, cur_cwd, agent, name)
    if name in ("rm", "mv", "rmdir", "unlink") or (name == "find" and targets and "-delete" in args):
        for p in (targets[:-1] if name == "mv" else targets):
            inside = protected_inside(rel(p, cur_cwd))
            if inside: block(f"이 폴더를 지우거나 옮기면 보호 파일이 함께 사라집니다: {inside} ({name} {p})")
            team_tree(p, cur_cwd, name)
            ask_harness(rel(p, cur_cwd), inside=True)
    return cur_cwd

def main():
    try:
        d = json.load(sys.stdin)
    except Exception:
        block("훅이 받은 입력을 읽지 못해 막습니다")
    if not isinstance(d, dict) or not d.get("tool_name"): block("훅이 받은 입력에 도구 이름이 없어 막습니다")
    tool = d.get("tool_name", "")
    ti = d.get("tool_input", {}) or {}
    cwd = d.get("cwd") or ROOT
    agent = d.get("agent_type") or ""
    global SID
    SID = d.get("session_id") if isinstance(d.get("session_id"), str) else ""
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        check_write(ti.get("file_path") or ti.get("notebook_path"), cwd, agent, tool)
    elif tool == "Read":
        r = rel(ti.get("file_path"), cwd)
        if r is not None and is_env_secret(r):
            block(f".env는 읽지 않습니다(값이 로그에 남음). 필요한 변수 이름은 .env.example을 보세요: {r}")
        if is_local(r): block(f"다른 작업의 개인 기록입니다. 읽지 않습니다: {r}")
    elif tool == "Grep":
        r = rel(ti.get("path"), cwd)
        g = ti.get("glob") or ""
        if (r is not None and is_env_secret(r)) or re.search(r"(^|[/{,*])\.env(\*|\.(?!example)|$|[},])", g):
            block(".env 내용을 검색하지 않습니다(값이 로그에 남음)")
        if is_local(r): block(f"다른 작업의 개인 기록입니다. 검색하지 않습니다: {r}")
    elif tool == "Bash":
        check_bash(ti.get("command", ""), cwd, agent)
    if ASK:   # 대화형에서 하네스 파일을 고치려 함: 막지 않고 사용자에게 묻는다(ASCII로 내보내 출력 인코딩에 걸리지 않게 한다)
        why = ("하네스 파일을 고치려 합니다: " + ", ".join(ASK[:5]) + (" 등" if len(ASK) > 5 else "")
               + ". 보호 규칙과 승인 절차가 바뀔 수 있으니 의도한 변경일 때만 허용하세요.")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask", "permissionDecisionReason": why}}))
    sys.exit(0)

main()

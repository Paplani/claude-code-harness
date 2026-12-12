#!/usr/bin/env python3
"""팀 방식의 작업(브랜치)을 만들고 옮기고 끝낸다. 사용자가 터미널에서 실행한다.
Claude 세션은 list만 실행할 수 있다(나머지는 protect.py가 막는다). harness.json에 team 절이 있을 때만 쓴다. 설명: .claude/docs/team.md

사용법:
  task.py start <feat|common>/<이름> [--title "제목"] [--scope 경로 ...]   새 작업 브랜치를 origin/<base>에서 만든다
  task.py switch <브랜치>          다른 작업(또는 base)으로 옮긴다. 개인 상태를 작업별로 치우고 꺼낸다(git switch 대신 쓴다)
  task.py sync                     origin/<base>를 병합하고, main의 승인 상태와 인계의 Git 행을 맞춘다
  task.py scope [경로 ...]         기능 작업의 쓰기 범위를 바꾼다(경로를 안 주면 범위 없음)
  task.py finish                   PR 검사를 먼저 돌려 보고, 작업 기록을 .claude/tasks/<작업>/으로 옮겨 PR에 올릴 모습으로 만든다
  task.py reopen                   finish를 없던 것으로 한다(끝냄 커밋을 되돌린다)
  task.py list [--fetch]           작업 목록(작업 중 · 끝냄 · merge됨)

브랜치 이름: feat/<이름>(기능: 코드를 쓴다) 또는 common/<이름>(공통: 요구사항·설계·설정만). 이름은 영문 소문자·숫자·-·_ 40자까지.
작업 이름(폴더)은 <종류>-<이름>이다. 작업 하나 = 브랜치 하나 = PR 하나.

개인 상태(커밋하지 않는 것: 사용자지시.md, status, ctx/, logs/, review-jobs/, *.prev.md)는 작업 트리에 한 벌뿐이라,
브랜치를 바꿀 때 .claude/local/<작업>/으로 치워 두고 다시 꺼낸다. 지금 놓인 개인 상태가 어느 작업 것인지는 .claude/state/ctx/task에 적는다.
이 폴더에서 Claude 세션·run.py·chat.py·검토 작업이 돌고 있으면 아무것도 바꾸지 않고 끝난다.
"""
import glob, json, os, re, shutil, subprocess, sys, time, unicodedata

sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
import harness_lib as L

nfc = lambda s: unicodedata.normalize("NFC", s)
H, A = nfc(".claude/handoff/인계.md"), nfc(".claude/handoff/승인기록.md")
P = lambda *a: os.path.join(ROOT, *a)
USAGE = "사용법: task.py start <feat|common>/<이름> [--title 제목] [--scope 경로 ...] | switch <브랜치> | sync | scope [경로 ...] | finish | reopen | list [--fetch]"


def say(s=""):
    print(s, flush=True)


def die(msg, code=1):
    print(msg, file=sys.stderr, flush=True); sys.exit(code)


def git(*a):
    """git을 조용히 돌려 결과를 돌려준다."""
    return subprocess.run(["git", "-C", ROOT, "-c", "core.quotepath=false", *a], capture_output=True, text=True, errors="replace")


def gitv(*a):
    """git을 그대로 돌린다(출력은 터미널로). 종료 코드를 돌려준다."""
    sys.stdout.flush(); sys.stderr.flush()
    return subprocess.run(["git", "-C", ROOT, *a]).returncode


def out(*a):
    return git(*a).stdout.strip()


def ok(*a):
    return git(*a).returncode == 0


def read(rel):
    return nfc(L.read_text(P(rel)))


def write(rel, text):
    os.makedirs(os.path.dirname(P(rel)), exist_ok=True)
    with open(P(rel), "w", encoding="utf-8") as f: f.write(text)


def short(rev="HEAD"):
    return out("rev-parse", "-q", "--verify", "--short=7", rev)


# ---------- 시작 전 확인 ----------
def busy():
    """이 작업 트리에서 돌고 있는 것(없으면 "")."""
    S = P(".claude/state")
    v = (L.read_text(os.path.join(S, "ctx/owner")).split("\n", 1)[0].split(None, 2) + ["", "", ""])[:3]
    if v[1].isdigit() and L.alive(v[1]) and L.pname(v[1]) == v[2].strip(): return f"Claude 세션(pid {v[1]})"
    for name in ("run.lock", "chat.lock"):
        pid = L.read_text(os.path.join(S, name, "pid")).strip()
        if pid.isdigit() and L.alive(pid): return f"{name[:-5]}.py(pid {pid})"
    for j in glob.glob(os.path.join(S, "review-jobs", "*")):
        pid = L.read_text(os.path.join(j, "pid")).strip()
        if pid.isdigit() and L.alive(pid) and not os.path.exists(os.path.join(j, "done")): return f"검토 작업(pid {pid})"
    return ""


def pre(clean=True):
    """돌고 있는 세션·검토가 없고, 병합 중이 아니고, 커밋 안 한 변경이 없어야 한다."""
    b = busy()
    if b: die(f"이 폴더에서 {b}이(가) 돌고 있습니다. 끝낸 뒤 다시 하세요")
    if not clean: return
    if L.merging(ROOT): die("병합 중입니다. 충돌을 풀고 커밋한 뒤 다시 하세요")
    dirty = [x[3:] for x in git("status", "--porcelain", "-z", "-uall").stdout.split("\0") if len(x) > 3]
    if dirty: die(f"커밋 안 한 변경이 있습니다({len(dirty)}개: {', '.join(dirty[:3])}). 먼저 커밋하세요")


def fetch(must=True):
    if "origin" not in out("remote").split():
        if must: die(f"{OB}가 없습니다(원격 origin이 없음). 먼저 {BASE}를 올리세요")
        say("경고: 원격 origin이 없습니다"); return False
    r = git("fetch", "-q", "origin")
    if r.returncode:
        if must: die("원격을 읽지 못했습니다. 연결을 확인하고 다시 하세요\n" + r.stderr.strip()[-300:])
        say("경고: 원격을 읽지 못했습니다. 마지막으로 받아 둔 것으로 계속합니다"); return False
    return True


def need_base():
    if not ok("rev-parse", "-q", "--verify", f"refs/remotes/{OB}^{{commit}}"): die(f"{OB}가 없습니다. 먼저 {BASE}를 올리세요")


def here():
    """지금 작업 (브랜치, 종류, 이름, 작업 이름, task.json). 작업 브랜치가 아니거나 개인 상태가 다른 작업 것이면 끝낸다."""
    br = L.branch(ROOT); k = L.task_of(br)
    meta = L.task_meta(ROOT, k[2]) if k else None
    if meta is None: die(f"작업 브랜치가 아닙니다: {br or '브랜치가 아닌 상태'}. `task.py start`로 만든 브랜치에서 하세요")
    cur = L.read_text(P(L.CTX_TASK)).strip()
    if cur != br: die(f"개인 상태가 다른 작업({cur or '없음'})의 것입니다. 먼저 `task.py switch {br}`를 실행하세요")
    return br, k[0], k[1], k[2], meta


# ---------- 개인 상태를 치우고 꺼내기 ----------
def personal():
    """작업 트리에 놓인 개인 상태(커밋하지 않는 것)의 저장소 기준 경로."""
    items = [nfc(".claude/handoff/사용자지시.md"), ".claude/state/status", ".claude/state/ctx", ".claude/state/logs", ".claude/state/review-jobs"]
    items += [nfc(os.path.relpath(x, ROOT)) for x in glob.glob(P(".claude/handoff", "*.prev.md"))]
    return [x for x in items if os.path.lexists(P(x))]


def key_of(br):
    k = L.task_of(br)
    return k[2] if k else "_base"


def owner_key():
    """지금 놓인 개인 상태의 주인(ctx/task에 적힌 브랜치). 적힌 것이 없으면 _base."""
    return key_of(L.read_text(P(L.CTX_TASK)).strip())


def stash(key):
    items = personal()
    if not items: return
    dst = P(L.LOCAL, key)
    if os.path.isdir(dst) and os.listdir(dst): dst += time.strftime(".겹침-%Y%m%d-%H%M%S")   # 있을 수 없는 상태. 덮어쓰지 않고 따로 둔다
    for x in items:
        to = os.path.join(dst, x[len(".claude/"):])
        os.makedirs(os.path.dirname(to), exist_ok=True)
        shutil.move(P(x), to)


def restore(key):
    """치워 둔 개인 상태를 꺼낸다. 꺼낸 것이 있으면 참."""
    src = P(L.LOCAL, key)
    if not os.path.isdir(src): return False
    got = False
    for sub in ("handoff", "state"):
        d = os.path.join(src, sub)
        for name in (os.listdir(d) if os.path.isdir(d) else []):
            to = P(".claude", sub, name)
            if os.path.lexists(to):                 # 그사이 생긴 것(빈 폴더 등)은 치워 둔다
                aside = P(L.LOCAL, time.strftime("_남은것-%Y%m%d-%H%M%S"), sub, name)
                os.makedirs(os.path.dirname(aside), exist_ok=True); shutil.move(to, aside)
            os.makedirs(os.path.dirname(to), exist_ok=True)
            shutil.move(os.path.join(d, name), to); got = True
    shutil.rmtree(src, ignore_errors=True)
    return got


def mark_task(br):
    os.makedirs(P(".claude/state/ctx"), exist_ok=True)
    write(L.CTX_TASK, br + "\n")


# ---------- 인계와 승인 기록 ----------
def set_row(t, k, v):
    new, n = re.subn(rf"^\|\s*{k}\s*\|.*\|\s*$", lambda m: f"| {k} | {v} |", t, count=1, flags=re.M)
    if not n: die(f'인계 첫 표에 "{k}" 행이 없습니다. 양식(.claude/handoff/_양식.md)대로 쓰세요')
    return new


def handoff_row(name):
    m = re.search(rf"^\|\s*{name}\s*\|(.*)\|\s*$", re.sub(r"<!--.*?-->", "", read(H), flags=re.S), re.M)
    return m.group(1).strip() if m else ""


def handoff_ok():
    rev, none = L.handoff_rev(handoff_row("Git"))
    return (bool(rev) or none) and L.git_handoff_ok(ROOT, rev)[0]


def git_row_to_head():
    """인계의 Git 행을 지금 HEAD로 고친다(이 뒤의 커밋에 인계.md가 들어가야 인계 검사와 맞는다)."""
    write(H, set_row(read(H), "Git", f"마지막 커밋: `{short()}` · 커밋 안 한 파일: 없음"))


def write_approvals(kind):
    """main의 승인 상태를 승인기록.md에 옮겨 적는다(달라진 것만). 적은 줄의 목록."""
    cur, add, at = L.approval_state(read(A)), [], short(OB)
    for name, h in L.base_approvals(ROOT, T, kind):
        c = cur.get(name)
        st, ch = (c[2], c[3]) if c else ("", "")
        if h is not None:
            if st != "승인" or (name == "설계 확인" and ch != h): add.append(f"- {L.now()} | {name} | 승인 | {h} | main@{at}")
        elif st == "승인":
            add.append(f"- {L.now()} | {name} | 취소 | {ch or '없음'} | main@{at}")
    if add:
        new = not os.path.exists(P(A))
        os.makedirs(os.path.dirname(P(A)), exist_ok=True)
        with open(P(A), "a", encoding="utf-8") as f:
            if new: f.write("# 승인 기록\n\n훅이 사용자의 승인을 적는 파일입니다. 세션은 고치지 못합니다. (시각 | 이름 | 승인·취소 | 설계_요약.md 지문 | 세션)\n\n")
            f.write("\n".join(add) + "\n")
    return add


def commit(msg, *paths):
    if gitv("add", "-A", "--", *paths) or gitv("commit", "-q", "-m", msg, "--", *paths): die("커밋하지 못했습니다")


def check_scope(paths):
    """범위 경로를 저장소 기준으로 고른다. 폴더는 /로 끝나게 한다."""
    res = []
    for x in paths:
        x = nfc(x)
        if not x or x.startswith(("/", "~", "-")) or ".." in x.split("/"): die(f"범위는 저장소 안의 상대 경로로 적으세요: {x!r}")
        n = os.path.normpath(x)
        if n in (".", ""): die(f"범위는 저장소 안의 상대 경로로 적으세요: {x!r}")
        if x.endswith("/") or os.path.isdir(P(n)): n += "/"
        elif not os.path.exists(P(n)) and "." not in os.path.basename(n):
            say(f"경고: {n}는 아직 없고 확장자도 없습니다. 폴더라면 끝에 /를 붙여 다시 주세요({n}/). 지금은 파일 하나로 봅니다")
        if n not in res: res.append(n)
    return res


def task_json(task, meta):
    write(L.task_dir(task) + "task.json", json.dumps(meta, ensure_ascii=False, indent=2) + "\n")


# ---------- 명령 ----------
def cmd_start(args):
    title, scope, br, i = "", [], "", 0
    while i < len(args):
        if args[i] == "--title" and i + 1 < len(args): title = args[i + 1]; i += 2
        elif args[i] == "--scope":
            i += 1
            while i < len(args) and not args[i].startswith("--"): scope.append(args[i]); i += 1
        elif not br and not args[i].startswith("-"): br = args[i]; i += 1
        else: die(USAGE, 2)
    k = L.task_of(br)
    if not k: die("브랜치 이름은 feat/<이름> 또는 common/<이름>입니다(이름: 영문 소문자·숫자·-·_ 40자까지. 한글 제목은 --title로)", 2)
    kind, _, task = k
    if kind == "common" and scope: die("공통 작업에는 범위를 주지 않습니다", 2)
    pre()
    if not ok("var", "GIT_COMMITTER_IDENT"): die("git 사용자 이름과 메일이 없습니다. git config user.name / user.email을 먼저 정하세요")
    fetch(); need_base()
    where = []
    if ok("cat-file", "-e", f"{OB}:{L.task_dir(task).rstrip('/')}"): where.append(f"{BASE}의 {L.task_dir(task)}")
    if git("ls-remote", "--exit-code", "--heads", "origin", f"refs/heads/{br}").returncode == 0: where.append(f"원격 브랜치 {br}")
    if ok("show-ref", "--verify", "-q", f"refs/heads/{br}"): where.append(f"로컬 브랜치 {br}")
    if os.path.exists(P(L.LOCAL, task)): where.append(f"{L.LOCAL}{task}")
    if where: die("같은 이름의 작업이 이미 있습니다: " + ", ".join(where))
    old = L.base_records(ROOT, OB)
    if old: die(f"{BASE}에 1인용 때의 작업 기록이 남아 있습니다({', '.join(old[:3])}{' 등' if len(old) > 3 else ''}). 팀 방식에서는 {BASE}의 기록 파일이 비어 있어야 합니다. "
                f"관리인이 {BASE}에서 남길 것은 .claude/tasks/solo/ 아래로 옮기고 나머지는 지워 커밋한 뒤 다시 하세요(.claude/scripts/setup.py --check가 같은 것을 봅니다)")
    scope = check_scope(scope)
    prev, key0 = L.branch(ROOT), owner_key()
    back = ["switch", "-q", prev] if prev else ["switch", "-q", "--detach", out("rev-parse", "HEAD")]   # 브랜치가 아닌 자리에서 시작했으면 그 커밋으로
    stash(key0)
    if gitv("switch", "-q", "-c", br, "--no-track", OB):
        restore(key0); die("브랜치를 만들지 못했습니다")
    try:
        base, day = short(), time.strftime("%Y-%m-%d")
        meta = {"title": title or br, "owner": L.user_name(ROOT), "scope": scope, "created": L.now()}
        task_json(task, meta)
        lines = write_approvals(kind)
        gates = " · ".join(f"{x.split(' | ')[1]} {day}" for x in lines if " | 승인 | " in x) or "없음"
        write(H, f"""# 인계

| 항목 | 내용 |
|---|---|
| 작성 | {time.strftime("%Y-%m-%d %H:%M")} |
| 상태 | GATE |
| 교대 | 진행 중 |
| 마감 | 없음 |
| 기준 문서 버전 | {BASE}@{base} |
| 통과한 관문 | {gates} |
| 반영한 지시 | 사용자지시.md 0줄까지 |
| 현재 단계 | 작업 시작 |
| Git | 마지막 커밋: `{base}` · 커밋 안 한 파일: 없음 |

## 1. 목표와 지금 상태
- 작업 {task}({L.KIND_KO[kind]} 작업): {meta["title"]}. 방금 만든 작업이고 아직 한 일이 없다.

## 2. 다음에 할 첫 행동
- 이 작업에서 할 일을 사용자에게 확인받고 시작한다.

## 3. 진행 중인 작업
없음

## 4. 지킬 조건과 정한 것의 이유
없음

## 5. 사용자 결정 대기
없음

## 6. 고객과 주고받을 것
없음

## 7. 하지 말 것 · 실패한 방법
없음

## 8. 검증 상태
없음

## 9. 이번 세션에서 고친 파일
- 없음

## 10. 다시 읽을 파일
없음
""")
        paths = [L.task_dir(task) + "task.json", H] + ([A] if os.path.exists(P(A)) else [])
        if gitv("add", "-A", "--", *paths) or gitv("commit", "-q", "-m", f"작업 시작: {task}", "--", *paths): raise RuntimeError("커밋하지 못했습니다")
    except BaseException as e:                       # 만들다 만 것을 지우고 원래 자리로 돌아간다
        for x in (L.task_dir(task).rstrip("/"), H, A):
            git("reset", "-q", "--", x)                         # 스테이징을 물리고
            if ok("cat-file", "-e", f"HEAD:{x}"): git("checkout", "-q", "--", x)   # 원래 있던 파일은 되살리고
            elif os.path.isdir(P(x)): shutil.rmtree(P(x), ignore_errors=True)       # 새로 만든 것만 지운다
            elif os.path.exists(P(x)): os.remove(P(x))
        if gitv(*back) == 0:
            git("branch", "-D", br); restore(key0)
        die(f"작업을 만들지 못했습니다: {e}")
    write(".claude/state/status", "GATE\n작업 시작 — 새 세션에서 할 일 확인\n")
    mark_task(br)
    write(".claude/state/ctx/start-commit", out("rev-parse", "HEAD") + "\n")
    say(f"작업 {task}을(를) 만들었습니다: 브랜치 {br} ({OB} {base}에서) · 담당 {meta['owner']} · 범위 {', '.join(scope) or '없음'}")
    for x in lines: say("  " + x)
    locked = [n for n, h in L.base_approvals(ROOT, T, kind) if h is None]
    if locked: say(f"  아직 {BASE}에 없어 잠긴 것: {', '.join(locked)} (해당 문서가 {BASE}에 merge된 뒤 `task.py sync`)")
    say("이제 이 폴더에서 Claude 세션을 시작하세요.")


def cmd_switch(args):
    if len(args) != 1: die(USAGE, 2)
    to = args[0]
    if to != BASE and not L.task_of(to): die(f"task.py는 작업 브랜치(feat/…, common/…)와 {BASE}만 옮깁니다: {to}", 2)
    pre()
    local, remote = ok("show-ref", "--verify", "-q", f"refs/heads/{to}"), ok("show-ref", "--verify", "-q", f"refs/remotes/origin/{to}")
    if not local and not remote: die(f"없는 브랜치입니다: {to} (원격에만 있으면 먼저 git fetch origin)")
    key0, key1 = owner_key(), key_of(to)
    stash(key0)
    if gitv("switch", "-q", to) if local else gitv("switch", "-q", "-c", to, "--track", f"origin/{to}"):
        restore(key0); die("브랜치를 옮기지 못했습니다")
    had = restore(key1)
    mark_task(to)
    k = L.task_of(to)
    if k and not had:
        meta = L.task_meta(ROOT, k[2]) or {}
        word = (handoff_row("상태").strip("`* ").split() or ["GATE"])[0] if os.path.exists(P(H)) else "GATE"
        if not meta.get("finished"): write(".claude/state/status", f"{word}\n다른 곳에서 하던 작업을 이어 옴(상태는 인계의 상태 행)\n")
        say("이 컴퓨터에는 이 작업의 개인 기록이 없습니다. 상태는 인계의 상태 행으로 맞췄습니다(사용자 발언 기록은 새로 시작합니다).")
    say(f"{to}(으)로 옮겼습니다." + ("" if k else " 여기서는 작업하지 않습니다(읽기만)."))


def cmd_sync(args):
    if args: die(USAGE, 2)
    pre()
    br, kind, _, task, meta = here()
    if meta.get("finished"): die("끝낸 작업입니다. 먼저 `task.py reopen`을 실행하세요")
    fetch(); need_base()
    if len(out("rev-list", "--parents", "-n", "1", "HEAD").split()) <= 2 and not handoff_ok():
        say("경고: 인계가 마지막 커밋과 맞지 않습니다(인계를 갱신하지 않은 커밋이 있습니다). 이번에 Git 행을 새로 적으면 그 차이가 가려집니다.")
    if ok("merge-base", "--is-ancestor", OB, "HEAD"):
        say(f"{OB}는 이미 들어 있습니다.")
    elif gitv("merge", "--no-ff", "--no-edit", "-m", f"{BASE} 병합 ({short(OB)})", OB):
        files = [x for x in out("diff", "--name-only", "--diff-filter=U").splitlines() if x]
        die("충돌이 났습니다: " + (", ".join(files) or "(파일 목록을 읽지 못함)") + "\n풀고 커밋한 뒤 `task.py sync`를 다시 실행하세요. (병합은 멈춘 채 두었습니다)")
    lines = write_approvals(kind)
    merge = len(out("rev-list", "--parents", "-n", "1", "HEAD").split()) > 2
    if not lines and not merge:
        say("바뀐 것이 없습니다."); return
    git_row_to_head()
    commit(f"{BASE} 맞춤: 승인 기록과 인계의 Git 행", H, *([A] if os.path.exists(P(A)) else []))
    for x in lines: say("  " + x)
    say(f"{OB}({short(OB)})에 맞췄습니다.")


def cmd_scope(args):
    pre()
    br, kind, _, task, meta = here()
    if meta.get("finished"): die("끝낸 작업입니다. 먼저 `task.py reopen`을 실행하세요")
    if kind != "feat": die("범위는 기능 작업(feat/)에만 둡니다")
    scope = check_scope(args)
    if scope == (meta.get("scope") or []):
        say("범위가 그대로입니다: " + (", ".join(scope) or "없음")); return
    if not handoff_ok(): say("경고: 인계가 마지막 커밋과 맞지 않습니다(인계를 갱신하지 않은 커밋이 있습니다). 이번에 Git 행을 새로 적으면 그 차이가 가려집니다.")
    old = ", ".join(meta.get("scope") or []) or "없음"
    meta["scope"] = scope; task_json(task, meta)
    git_row_to_head()
    commit(f"작업 범위 변경: {old} → {', '.join(scope) or '없음'}", L.task_dir(task) + "task.json", H)
    say(f"범위: {old} → {', '.join(scope) or '없음'}")


def team_check(*a):
    sys.stdout.flush()
    return subprocess.run([sys.executable, "-I", P(".claude/scripts/team-check.py"), "check", "--base", OB, "--head", "HEAD", "--branch", L.branch(ROOT), *a]).returncode


def cmd_finish(args):
    if args: die(USAGE, 2)
    pre()
    br, kind, _, task, meta = here()
    if meta.get("finished"): die("이미 끝낸 작업입니다")
    fetch(must=False); need_base()
    if not ok("cat-file", "-e", f"HEAD:{H}"): die("인계가 커밋돼 있지 않습니다. 세션에서 handoff-commit.py로 인계를 커밋한 뒤 다시 하세요")
    if team_check("--pre"): die("PR 검사에 걸려 끝내지 않았습니다. 위의 것을 고치고 다시 하세요")
    mb = out("merge-base", OB, "HEAD")
    recs = [nfc(x) for x in git("diff", "--name-only", "--no-renames", "-z", mb, "HEAD", "--", *L.REC_DIRS).stdout.split("\0") if x]
    recs = [x for x in recs if L.is_record(x)]
    for p in recs:                                   # 기록을 작업 폴더로 옮기고 원래 자리는 갈림 커밋 때의 모습으로
        to = P(L.task_dir(task), p[len(".claude/"):])
        if os.path.lexists(P(p)):
            os.makedirs(os.path.dirname(to), exist_ok=True); shutil.copy2(P(p), to)
        old = L.show(ROOT, mb, p)
        if old is None:
            if os.path.lexists(P(p)): os.remove(P(p))
        else:
            os.makedirs(os.path.dirname(P(p)), exist_ok=True)
            with open(P(p), "wb") as f: f.write(old)
    meta["finished"] = L.now(); task_json(task, meta)
    if gitv("add", "-A", "--", L.task_dir(task).rstrip("/"), *recs) or gitv("commit", "-q", "-m", f"작업 끝냄: {task}\n\nHarness-Finish: {task}"):
        gitv("reset", "-q", "--hard", "HEAD")        # 끝내기 전으로 되돌린다(시작할 때 작업 트리가 깨끗한 것을 확인했다)
        git("clean", "-qfd", "--", L.task_dir(task).rstrip("/"))
        die("끝냄 커밋을 만들지 못해 끝내기 전으로 되돌렸습니다. 커밋이 왜 실패했는지(커밋 훅 등) 확인한 뒤 다시 하세요")
    if team_check(): die("끝냄 커밋을 만들었지만 PR 검사에 걸렸습니다. `task.py reopen`으로 되돌린 뒤 고치세요")
    say(f"작업 {task}을(를) 끝냈습니다(기록 {len(recs)}개를 {L.task_dir(task)}로 옮김).")
    up = out("rev-parse", "-q", "--verify", f"refs/remotes/origin/{br}")
    if up and not ok("merge-base", "--is-ancestor", up, "HEAD"):
        say(f"이미 올린 브랜치를 다시 열었다가 끝냈습니다. `git push --force-with-lease origin {br}`로 올리세요. `git pull`은 하지 마세요.")
    else:
        say(f"`git push -u origin {br}`로 올리고, GitHub에서 {BASE}로 가는 PR을 여세요.")
    say("승인: 관리인(작성자가 관리인이면 대리 승인자). 고칠 것이 생기면 `task.py reopen` → 고침 → `task.py finish`.")


def cmd_reopen(args):
    if args: die(USAGE, 2)
    pre()
    br, kind, _, task, meta = here()
    if not meta.get("finished"): die("끝낸 작업이 아닙니다")
    if f"Harness-Finish: {task}" not in out("log", "-1", "--format=%B").splitlines():
        die(f"끝낸 뒤에 다른 커밋이 있습니다: {short()}. 직접 확인하세요")
    fetch(must=False)
    if ok("cat-file", "-e", f"{OB}:{L.task_dir(task).rstrip('/')}"): die(f"이미 {BASE}에 들어간 작업입니다. 새 작업을 시작하세요")
    if gitv("reset", "-q", "--hard", "HEAD~1"): die("끝냄 커밋을 되돌리지 못했습니다")   # 작업 트리가 깨끗한 것을 위에서 확인했다. 끝냄 커밋에는 파일 옮기기만 있다
    say(f"작업 {task}을(를) 다시 열었습니다(끝냄 커밋을 되돌림). 고친 뒤 `task.py finish`를 다시 실행하세요.")
    if ok("show-ref", "--verify", "-q", f"refs/remotes/origin/{br}"): say("이미 올린 브랜치라면 다음 finish 뒤에 `git push --force-with-lease`로 올려야 합니다.")


def cmd_list(args):
    if args not in ([], ["--fetch"]): die(USAGE, 2)
    if args: fetch()
    rows = {}
    for x in out("ls-tree", "--name-only", OB, L.TASKS).splitlines():
        t = x[len(L.TASKS):]
        m = L.task_meta(ROOT, t, OB) or {}
        rows[t] = [t, "-", m.get("owner", "?"), ", ".join(m.get("scope") or []) or "없음", "merge됨", m.get("title", "")]
    refs = out("for-each-ref", "--format=%(refname)", "refs/remotes/origin").splitlines() + out("for-each-ref", "--format=%(refname)", "refs/heads").splitlines()
    for ref in refs:                                 # 원격에 있는 것을 먼저 싣고, 이 컴퓨터에만 있는 것을 더한다
        br = re.sub(r"^refs/(?:heads|remotes/origin)/", "", ref)
        k = L.task_of(br)
        if not k or k[2] in rows: continue
        m = L.task_meta(ROOT, k[2], ref)
        if m is None: continue
        where = br + ("" if ref.startswith("refs/remotes/") else " (이 컴퓨터에만)")
        rows[k[2]] = [k[2], where, m.get("owner", "?"), ", ".join(m.get("scope") or []) or "없음", "끝냄" if m.get("finished") else "작업 중", m.get("title", "")]
    say("| 작업 | 브랜치 | 담당 | 범위 | 상태 | 제목 |\n|---|---|---|---|---|---|")
    for t in sorted(rows): say("| " + " | ".join(str(c) for c in rows[t]) + " |")
    say(f"\n작업 {len(rows)}개 (기준: 마지막으로 받아 온 {OB}. 최신으로 보려면 --fetch)")


T = L.team(ROOT)
if not T: die("팀 방식이 아닙니다(.claude/harness.json에 team 절이 없습니다). 설명: .claude/docs/team.md", 2)
BASE = T["base"]; OB = f"origin/{BASE}"
CMDS = {"start": cmd_start, "switch": cmd_switch, "sync": cmd_sync, "scope": cmd_scope, "finish": cmd_finish, "reopen": cmd_reopen, "list": cmd_list}
if len(sys.argv) < 2 or sys.argv[1] not in CMDS: die(USAGE, 2)
CMDS[sys.argv[1]](sys.argv[2:])

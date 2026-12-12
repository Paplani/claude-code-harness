#!/usr/bin/env python3
"""팀 방식의 PR 검사. 파일 규칙과 절차 누락을 잡는다(누가 승인했는가는 GitHub의 브랜치 보호와 CODEOWNERS가 맡는다).
PR의 코드는 체크아웃하지도 실행하지도 않는다. Git 객체를 읽기만 한다. 규칙은 base의 harness.json으로 판정한다. 설명: .claude/docs/team.md

사용법:
  team-check.py check --base <커밋> --head <커밋> --branch <브랜치 이름> [--pre] [--summary <파일>]
      검사만 한다(네트워크를 쓰지 않는다). 실패가 있으면 exit 1. task.py finish가 로컬에서 부른다.
      --pre: 끝내기(finish) 전의 모습으로 본다(기록이 원래 자리에 있다. C1·C2는 보지 않는다).
  team-check.py ci
      GitHub Actions(.github/workflows/harness-team.yml)가 부른다. pull_request_target이면 그 PR을,
      base로의 push면 열려 있는 PR 전부를 검사해 PR 머리 커밋에 커밋 상태(harness-team)를 남기고 작업 요약을 적는다.

검사 항목(C는 실패, W는 경고):
  C1 브랜치 이름·작업 폴더·task.json   C2 기록 파일이 정리됨(finish)        C3 종류별로 바꿀 수 있는 파일
  C4 작업 범위                         C5 개인 파일이 커밋 이력에 없음      C6 공유 문서가 base와 같고 설계가 main에 있음(기능)
  C7 관문 승인(기능)                   C8 구현 검토·지적표·재확인·검토 뒤 변경 없음(기능)
  C9 설계 문서의 문서 검토·지적표(공통) C10 채우지 않은 곳 없음(공통)        C11 요구사항이 먼저 main에(공통)
  C12 PR 머리의 팀 설정과 CODEOWNERS
  W1 하네스·설정 파일을 바꿈  W2 작업 범위가 도중에 바뀜  W3 구현 검토 뒤 main의 설계가 바뀜
  W4 요구사항을 바꿨는데 설계 요약은 그대로  W5 성공 기준을 바꿈
  W6 마지막 검토의 대상 밖에서 바뀐 파일이 있음
"""
import json, os, re, subprocess, sys, unicodedata

sys.dont_write_bytecode = True                      # 프로젝트에 __pycache__를 만들지 않는다
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, ".claude", "scripts"))
import harness_lib as L

nfc = lambda s: unicodedata.normalize("NFC", s)
CONTEXT = "harness-team"
PERSONAL = "개인 파일(사용자지시.md · .env · status · ctx/ · .claude/local/)"


def git(*a):
    return subprocess.run(["git", "-C", ROOT, "-c", "core.quotepath=false", *a], capture_output=True, text=True, errors="replace")


def names(*a):
    return [nfc(x) for x in git(*a).stdout.split("\0") if x]


def text_at(rev, path):
    raw = L.show(ROOT, rev, path)
    return None if raw is None else nfc(raw.decode("utf-8", "replace"))


def personal(p):
    b = os.path.basename(p)
    return (b == nfc("사용자지시.md") or ((b == ".env" or b.startswith(".env.")) and not b.startswith(".env.example"))
            or p == ".claude/state/status" or p.startswith((".claude/state/ctx/", L.LOCAL)) or re.search(r"(^|/)\.claude/tasks/[^/]+/state/(status$|ctx/)", p) is not None)


def run_checks(base, head, br, pre=False):
    """(결과 목록 [(번호, 통과·실패·경고·건너뜀, 문구)], 요약에 쓸 정보)"""
    res, info = [], {"branch": br}
    def add(i, okay, msg="", warn=False):
        res.append((i, "통과" if okay else "경고" if warn else "실패", "" if okay else msg))
    def skip(i, why): res.append((i, "건너뜀", why))

    try: conf = json.loads(L.show(ROOT, base, ".claude/harness.json").decode("utf-8"))
    except Exception: conf = None
    t = L.team(ROOT, conf)
    if not t:
        return [("C12", "실패", "base의 .claude/harness.json에 team 절이 없습니다. 팀 설정을 먼저 base에 올리세요")], info
    lite = conf.get("profile", "full") == "lite"
    k = L.task_of(br)
    if not k:
        return [("C1", "실패", f"브랜치 이름이 규칙(feat/<이름>, common/<이름>)에 맞지 않습니다: {br}. `task.py start`로 새 작업을 만드세요")], info
    kind, _, task = k
    TD = L.task_dir(task)
    meta = L.task_meta(ROOT, task, head)
    info.update(task=task, kind=kind, meta=meta or {})
    mb = git("merge-base", base, head).stdout.strip()
    if not mb: return [("C1", "실패", "base와 이어지지 않는 브랜치입니다")], info
    changed = names("diff", "--name-only", "--no-renames", "-z", mb, head)
    info["changed"] = len(changed)
    rec = (lambda p: p) if pre else (lambda p: TD + p[len(".claude/"):])      # 기록 파일이 지금 있는 자리
    own = lambda p: p.startswith(TD) or (pre and L.is_record(p))

    # C1 · C2
    if pre: skip("C1", "끝내기 전"); skip("C2", "끝내기 전")
    else:
        add("C1", meta is not None and git("cat-file", "-e", f"{base}:{TD.rstrip('/')}").returncode != 0,
            "작업 폴더가 없거나 이미 있는 작업 이름입니다. `task.py start`로 새 작업을 만드세요")
        left = [p for p in changed if L.is_record(p)]
        add("C2", not left and bool(meta and meta.get("finished")), "작업 기록이 정리되지 않았습니다. `task.py finish`를 실행하세요" + (f" ({left[0]})" if left else ""))

    # C3 · C4
    bad = [p for p in changed if not own(p) and not L.is_record(p) and not L.kind_allows(kind, p, t, conf)[0]]
    add("C3", not bad, f"이 작업({L.KIND_KO[kind]})에서는 바꿀 수 없는 파일입니다: {', '.join(bad[:3])}" + (f" 외 {len(bad) - 3}개" if len(bad) > 3 else ""))
    scope = (meta or {}).get("scope") or []
    if kind == "feat" and scope:
        out_ = [p for p in changed if not L.is_record(p) and not L.task_scope_ok(p, scope, task)]
        add("C4", not out_, f"작업 범위({', '.join(scope)}) 밖 파일을 바꿨습니다: {', '.join(out_[:3])}" + (f" 외 {len(out_) - 3}개" if len(out_) > 3 else ""))
    else: skip("C4", "범위 없음")

    # C5: PR의 모든 커밋(병합 커밋은 부모마다 견준다)
    hit = ""
    for c in git("rev-list", f"{base}..{head}").stdout.split():
        p = next((x for x in names("diff-tree", "-m", "--root", "--no-commit-id", "--name-only", "--no-renames", "-r", "-z", c) if personal(x)), "")
        if p: hit = f"{c[:7]} {p}"; break
    add("C5", not hit, f"개인 파일이 커밋 이력에 있습니다: {hit}")

    # C6 · C7 · C8 (기능)
    last_rev = None
    if kind == "feat":
        diff = names("diff", "--name-only", "--no-renames", "-z", base, head, "--", *t["shared"])
        ready = lite or (L.on_base(ROOT, t, L.REQ, base) and L.on_base(ROOT, t, L.SUMMARY, base))
        add("C6", not diff and ready, f"main의 설계가 바뀌었거나 아직 없습니다. `task.py reopen` → `sync` → `finish` 하세요" + (f" ({diff[0]})" if diff else ""))
        AP = nfc(".claude/handoff/승인기록.md")
        was = set((text_at(mb, AP) or "").splitlines())             # base에 있던 줄(1인용 때의 옛 승인)은 이 작업의 승인이 아니다
        ap = L.approval_state("\n".join(x for x in (text_at(head, rec(AP)) or "").splitlines() if x not in was))
        gates = ["관문 ②"] + ([] if lite else ["관문 ①"])
        miss = [g for g in sorted(gates) if (ap.get(g) or ["", "", ""])[2] != "승인"]
        info["gates"] = {g: ap[g] for g in ("관문 ①", "관문 ②") if g in ap}
        add("C7", not miss, f"관문 승인이 없습니다: {', '.join(miss)}")
        okay, why, last_rev = review_ok("구현", head, base, task, rec, info, recheck=True)
        add("C8", okay, why)
    else:
        for i in ("C6", "C7", "C8"): skip(i, "공통 작업")

    # C9 · C10 · C11 (공통)
    if kind == "common":
        docs = [p for p in changed if p in L.DESIGN_DOCS]
        if docs:
            okay, why, _ = review_ok("문서", head, base, task, rec, info, recheck=False)
            add("C9", okay, why)
        else: skip("C9", "설계 문서를 바꾸지 않음")
        raw = [p for p in changed if L.is_shared(p, t) and L.show(ROOT, head, p) is not None and not L.doc_ready(L.show(ROOT, head, p), p)]
        add("C10", not raw, f"채우지 않은 곳이 있습니다: {', '.join(raw)}")
        if lite: skip("C11", "lite")
        else: add("C11", not docs or L.on_base(ROOT, t, L.REQ, base), "요구사항이 먼저 main에 merge돼야 합니다")
    else:
        for i in ("C9", "C10", "C11"): skip(i, "기능 작업")

    # C12: PR 머리의 설정
    try: hconf = json.loads(L.show(ROOT, head, ".claude/harness.json").decode("utf-8"))
    except Exception: hconf = None
    probs = ["harness.json을 읽지 못했습니다"] if not isinstance(hconf, dict) else L.team_problems(hconf.get("team"))
    if not probs and not L.codeowners_ok(text_at(head, ".github/CODEOWNERS"), hconf["team"]):
        probs.append(".github/CODEOWNERS의 모든 줄의 소유자는 관리인과 대리 승인자 두 사람뿐이어야 하고 `* @관리인 @대리승인자` 줄이 있어야 합니다")
    add("C12", not probs, "팀 설정이 올바르지 않습니다: " + "; ".join(probs))

    # 경고
    hs = [p for p in changed if L.path_class(p, t, conf) in ("harness", "github", "gitmeta")]
    if hs: add("W1", False, f"하네스·설정 파일을 바꿨습니다({', '.join(hs[:3])}{' 등' if len(hs) > 3 else ''}). 관리인이 직접 확인하세요", warn=True)
    if kind == "feat":
        first = (git("rev-list", "--first-parent", f"{mb}..{head}").stdout.split() or [head])[-1]
        m0 = L.task_meta(ROOT, task, first)
        s0 = (m0 or {}).get("scope") or []
        if m0 is not None and s0 != scope: add("W2", False, f"범위가 바뀌었습니다: {', '.join(s0) or '없음'} → {', '.join(scope) or '없음'}", warn=True)
        tg = [x.strip().rstrip("/") for x in info.get("final_targets", "").split(",") if x.strip()]
        loose = [p for p in changed if not own(p) and not L.is_record(p) and not any(x in ("", ".") or p == x or p.startswith(x + "/") for x in tg)] if last_rev and "." not in tg else []
        if loose: add("W6", False, f"마지막 검토의 대상({', '.join(tg) or '없음'}) 밖에서 바뀐 파일이 있습니다: {', '.join(loose[:3])}" + (f" 외 {len(loose) - 3}개" if len(loose) > 3 else "") + ". 검토받지 않은 변경인지 확인하세요", warn=True)
        if last_rev and L.show(ROOT, last_rev, L.SUMMARY) != L.show(ROOT, base, L.SUMMARY):
            add("W3", False, "구현 검토 뒤에 main의 설계가 바뀌었습니다. 영향이 없는지 확인하세요", warn=True)
    else:
        if L.REQ in changed and L.SUMMARY not in changed and L.on_base(ROOT, t, L.SUMMARY, base):
            add("W4", False, "요구사항을 바꿨는데 설계 요약은 그대로입니다. 영향이 없으면 PR 설명에 그렇게 적으세요", warn=True)
        if L.GOALS in changed and L.show(ROOT, base, L.GOALS) is not None:
            add("W5", False, "성공 기준을 바꿨습니다. 관리인이 직접 확인하세요", warn=True)
    return res, info


def review_ok(lens, head, base, task, rec, info, recheck):
    """검토 결과와 그 지적표가 있고 지적이 모두 처리됐는가. (참·거짓, 문구, 마지막 검토 커밋)
    recheck(구현): 고침으로 처리한 지적이 있으면 재확인 결과가 있고 남은 것이 없어야 하며, 마지막 검토 뒤에 코드가 바뀌지 않아야 한다."""
    RV, RP = rec(".claude/reviews/"), rec(".claude/state/reports/")
    revs = {}
    for p in names("ls-tree", "-r", "--name-only", "-z", head, "--", RV.rstrip("/")):
        if not p.endswith(".md") or p.endswith("_FAILED.md"): continue
        txt = text_at(head, p) or ""
        m = re.match(r"<!--(.*?)-->", txt, re.S)
        f = dict(re.findall(r"(대상|관점|엔진|모델|시각)\s*[:：]\s*([^·]+?)\s*(?=·|$)", m.group(1).strip())) if m else {}
        c = re.search(r"<!--\s*검토 커밋\s*[:：]\s*([0-9a-f]{7,64})\s*-->", txt)
        revs.setdefault(f.get("관점", ""), []).append({"targets": f.get("대상", ""), "at": f.get("시각", ""), "name": os.path.basename(p), "path": p, "text": txt, "commit": c.group(1) if c else "", "engine": f.get("엔진", ""), "model": f.get("모델", "")})
    tables = {}
    for p in names("ls-tree", "-r", "--name-only", "-z", head, "--", RP.rstrip("/")):
        txt = text_at(head, p) or ""
        m = re.match(r"\W*검토 결과\s*[:：]\s*`?(?:\.claude/reviews/)?([^\s`/]+\.md)`?\s*$", next((x for x in txt.splitlines() if x.strip()), ""))
        if m: tables[nfc(m.group(1))] = txt
    mine = sorted(revs.get(lens, []), key=lambda r: r["at"])
    if not mine: return False, f"{lens} 검토 결과가 없습니다", None
    fixed = []                                       # 고친 지적이 있는 검토와 그 수
    for r in mine:                                   # 이 관점의 검토는 하나도 빠짐없이 지적표와 맞아야 한다(늦은 검토 하나로 앞의 지적을 덮지 못한다)
        tb = tables.get(r["name"])
        if tb is None: return False, f"{lens} 검토 결과({r['name']})의 지적표가 없습니다. 지적표 첫 줄에 `검토 결과: .claude/reviews/{r['name']}`를 적으세요", None
        bad, n, how = L.findings_ok(r["text"], tb)
        info.setdefault("reviews", []).append({"lens": lens, "file": r["path"], "engine": r["engine"], "model": r["model"], "commit": r["commit"][:7], "n": n, "how": how})
        if bad: return False, f"처리 안 된 지적이 있습니다({lens} 검토 {r['name']}): {bad[0]}" + (f" 외 {len(bad) - 1}건" if len(bad) > 1 else ""), None
        if how.get("고침"): fixed.append((r, how["고침"]))
    last = mine[-1]
    if not recheck: return True, "", last["commit"] or None
    rechecks = sorted(revs.get("재확인", []), key=lambda r: r["at"])

    def summ(rc):                                    # 재확인 요약 줄 → (고쳐짐, 안 고쳐짐, 알 수 없음, 새 문제). 없으면 None
        ms = re.findall(r"재확인 요약\s*[:：]\s*고쳐짐\s*(\d+)\s*·\s*안 고쳐짐\s*(\d+)\s*·\s*알 수 없음\s*(\d+)\s*·\s*새 문제\s*(\d+)", rc["text"])
        return tuple(int(x) for x in ms[-1]) if ms else None
    NOSUM = "재확인 결과({})에 '재확인 요약: 고쳐짐 N · 안 고쳐짐 N · 알 수 없음 N · 새 문제 N' 줄이 없습니다"
    LEFT = "재확인에서 남은 것이 있습니다: 안 고쳐짐 {} · 알 수 없음 {} · 새 문제 {}"
    used = None
    # ① 고친 지적이 있는 구현 검토마다: 그 뒤의 재확인 가운데 남은 것이 없고 고쳐짐이 그 수 이상인 것이 하나는 있어야 한다
    #    (뒤에 다른 구현 검토나 빈 재확인이 생겨도 실패한 재확인이 덮이지 않는다)
    for r, n in fixed:
        after = [x for x in rechecks if x["at"] >= r["at"]]
        if not after: return False, "고친 지적이 있는데 재확인 검토 결과가 없습니다", None
        good = [x for x in after if summ(x) and not any(summ(x)[1:]) and summ(x)[0] >= n]
        if not good:
            s = summ(after[-1])
            if s is None: return False, NOSUM.format(after[-1]["name"]), None
            if any(s[1:]): return False, LEFT.format(*s[1:]), None
            return False, f"지적표에서 고쳤다고 한 지적은 {n}건인데 재확인에서 고쳐짐은 {s[0]}건입니다", None
        used = good[-1]
    # ② 마지막 구현 검토 뒤의 가장 늦은 재확인: 고친 지적이 없어도(PR에서 받은 수정 요청 등) 그 재확인이 마지막 검토다.
    #    남은 것이 없어야 한다. 고쳐짐 수는 앞의 지적표와 다시 견주지 않는다(①에서 봤다)
    final = last
    again = [x for x in rechecks if x["at"] >= last["at"]]
    if again:
        final = used = again[-1]; s = summ(final)
        if s is None: return False, NOSUM.format(final["name"]), None
        if any(s[1:]): return False, LEFT.format(*s[1:]), None
    if used: info["reviews"].append({"lens": "재확인", "file": used["path"], "engine": used["engine"], "model": used["model"], "commit": used["commit"][:7], "n": sum(summ(used)), "how": {}})
    info["final_targets"] = final["targets"]
    if not final["commit"]: return False, f"검토 결과({final['name']})에 검토 커밋이 적혀 있지 않습니다. 지금의 claude-review.py로 다시 검토받으세요", None
    okay, why = L.changed_after(ROOT, final["commit"], head, base, task)
    if not okay: return False, f"마지막 검토 뒤에 코드를 바꿨습니다({why}). 다시 검토받으세요", final["commit"]
    return True, "", final["commit"]


def tally(res):
    c = {k: sum(1 for r in res if r[1] == k) for k in ("통과", "실패", "경고")}
    return c, f"통과 {c['통과']} · 실패 {c['실패']}" + (f" · 경고 {c['경고']}" if c["경고"] else "")


def lines(res):
    return [f"[{st}] {i}" + (f" {msg}" if msg else "") for i, st, msg in res if st != "건너뜀"]


def summary(res, info, title=""):
    """작업 요약(마크다운): 관리인이 PR에서 볼 것."""
    m, c = info.get("meta") or {}, tally(res)
    out = [f"### {title or info.get('branch', '')} — {c[1]}", "",
           f"- 작업: {info.get('task', '?')} ({L.KIND_KO.get(info.get('kind'), '?')}) · 담당 {m.get('owner', '?')} · 제목 {m.get('title', '')}",
           f"- 범위: {', '.join(m.get('scope') or []) or '없음'} · 바뀐 파일 {info.get('changed', '?')}개"]
    for g, v in sorted((info.get("gates") or {}).items()):
        out.append(f"- {g}: {v[2]} {v[0]}" + (f" · 승인자 {v[5]}" if len(v) > 5 and v[5] else ""))
    for r in info.get("reviews") or []:
        how = " · ".join(f"{k} {v}" for k, v in sorted(r["how"].items()))
        out.append(f"- {r['lens']} 검토: {r['engine']}({r['model']}) · 검토 커밋 {r['commit'] or '없음'} · 지적 {r['n']}건" + (f"({how})" if how else "") + f" · `{r['file']}`")
    out += ["- 이 PR의 승인 규칙: 관리인(작성자가 관리인이면 대리 승인자)", "", "| 항목 | 결과 | 내용 |", "|---|---|---|"]
    out += [f"| {i} | {st} | {msg.replace('|', '/')} |" for i, st, msg in res]
    return "\n".join(out) + "\n"


# ---------- 로컬 검사 ----------
def cmd_check(args):
    opt, pre, i = {}, False, 0
    while i < len(args):
        if args[i] == "--pre": pre = True; i += 1
        elif args[i] in ("--base", "--head", "--branch", "--summary") and i + 1 < len(args): opt[args[i][2:]] = args[i + 1]; i += 2
        else: usage()
    if not all(k in opt for k in ("base", "head", "branch")): usage()
    rev = lambda x: git("rev-parse", "-q", "--verify", x + "^{commit}").stdout.strip()
    base, head = rev(opt["base"]), rev(opt["head"])
    if not base or not head: print("없는 커밋입니다: " + (opt["base"] if not base else opt["head"]), file=sys.stderr); sys.exit(2)
    res, info = run_checks(base, head, opt["branch"], pre)
    c, line = tally(res)
    print("\n".join(lines(res))); print(f"PR 검사{'(끝내기 전)' if pre else ''}: {line}")
    if "summary" in opt:
        with open(opt["summary"], "a", encoding="utf-8") as f: f.write(summary(res, info))
    sys.exit(1 if c["실패"] else 0)


# ---------- GitHub Actions ----------
def api(method, path, body=None):
    import urllib.request
    url = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/") + path
    if not url.startswith(("https://", "http://127.0.0.1:", "http://localhost:")): raise RuntimeError("API 주소가 https가 아닙니다")
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode("utf-8"), method=method, headers={
        "Authorization": "Bearer " + os.environ.get("GITHUB_TOKEN", ""), "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "harness-team-check", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
    return json.loads(raw.decode("utf-8")) if raw.strip() else None


def cmd_ci():
    repo, event = os.environ["GITHUB_REPOSITORY"], os.environ.get("GITHUB_EVENT_NAME", "")
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f: ev = json.load(f)
    base_sha = git("rev-parse", "HEAD").stdout.strip()             # 체크아웃한 base(이 커밋의 코드와 설정으로 검사한다)
    t = L.team(ROOT)
    if not t: print("base의 harness.json에 team 절이 없습니다. 검사하지 않습니다."); sys.exit(1)
    url = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{repo}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"
    out_ = os.environ.get("GITHUB_STEP_SUMMARY")

    def note(text):
        print(text)
        if out_:
            with open(out_, "a", encoding="utf-8") as f: f.write(text + "\n")

    def post(sha, state, desc):
        api("POST", f"/repos/{repo}/statuses/{sha}", {"state": state, "description": desc[:140], "context": CONTEXT, "target_url": url})

    def one(pr):
        n, sha, br = pr["number"], pr["head"]["sha"], pr["head"]["ref"]
        title = f"PR #{n} {br}"
        if pr["base"]["ref"] != t["base"]:              # 다른 브랜치로 가는 PR: 검사 대상이 아니다. 같은 커밋이 base로 가는 PR에도 걸려 있을 수 있어 상태를 쓰지 않는다
            note(f"### {title} — 건너뜀({t['base']}로 가는 PR이 아닙니다)"); return
        if (pr["head"].get("repo") or {}).get("full_name") != repo:   # 커밋을 받아 오기 전에 판정한다
            post(sha, "failure", f"이 저장소의 작업 브랜치에서 {t['base']}로 올린 PR만 받습니다")
            note(f"### {title} — 받지 않는 PR(포크에서 올림)"); return
        ref = f"refs/remotes/pull/{int(n)}"
        r = git("fetch", "-q", "--no-tags", "origin", f"+refs/pull/{int(n)}/head:{ref}")
        if r.returncode: raise RuntimeError("PR 커밋을 받지 못했습니다: " + r.stderr.strip()[-200:])
        if git("rev-parse", ref).stdout.strip() != sha:
            note(f"### {title} — 건너뜀(그사이 새 커밋이 올라왔습니다. 그 커밋의 실행이 검사합니다)"); return
        res, info = run_checks(base_sha, sha, br)
        c, line = tally(res)
        now = (api("GET", f"/repos/{repo}/git/ref/heads/{t['base']}") or {}).get("object", {}).get("sha")
        if now != base_sha:                         # 그사이 base가 바뀌었다: 낡은 기준의 결과를 쓰지 않는다(base로의 push 실행이 다시 검사한다)
            note(f"### {title} — 건너뜀(검사하는 동안 {t['base']}가 바뀌었습니다. 뒤따르는 실행이 최신 기준으로 적습니다)"); return
        post(sha, "failure" if c["실패"] else "success", line + (": " + next(m for _, s, m in res if s == "실패") if c["실패"] else ""))
        note(summary(res, info, title))

    if event == "pull_request_target": prs = [ev["pull_request"]]
    elif event == "push":
        prs, page = [], 1
        while True:
            got = api("GET", f"/repos/{repo}/pulls?state=open&base={t['base']}&per_page=100&page={page}") or []
            prs += got; page += 1
            if len(got) < 100: break
    else: print(f"다루지 않는 이벤트입니다: {event}"); sys.exit(1)
    broken = 0
    for pr in prs:
        try: one(pr)
        except Exception as e:                      # 한 PR에서 오류가 나도 나머지는 검사한다. 옛 통과 표시가 남지 않게 error를 남긴다
            broken += 1
            note(f"### PR #{pr.get('number')} — 검사 중 오류: {type(e).__name__}: {e}")
            try: post(pr["head"]["sha"], "error", f"검사 중 오류가 났습니다({type(e).__name__}). 실행 기록을 보세요")
            except Exception as e2: note(f"상태를 남기지 못했습니다: {type(e2).__name__}: {e2}")
    if not prs: note(f"열려 있는 PR이 없습니다({t['base']}).")
    sys.exit(1 if broken else 0)


def usage():
    print("사용법: team-check.py check --base <커밋> --head <커밋> --branch <브랜치> [--pre] [--summary <파일>] | ci", file=sys.stderr); sys.exit(2)


if len(sys.argv) >= 2 and sys.argv[1] == "check": cmd_check(sys.argv[2:])
elif sys.argv[1:] == ["ci"]: cmd_ci()
else: usage()

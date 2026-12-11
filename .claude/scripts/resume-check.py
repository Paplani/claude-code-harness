#!/usr/bin/env python3
"""새 세션이 일하기 전에 인계와 실제를 비교한 표를 만든다(session-start.py가 부른다). 다른 것이 있으면 exit 1.
"""
import os, sys
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import json, os, re, subprocess, sys, unicodedata
root = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else ROOT
sys.path.insert(0, os.path.join(root, ".claude/scripts"))
sys.dont_write_bytecode = True   # 프로젝트에 __pycache__를 만들지 않는다
import harness_lib
nfc = lambda s: unicodedata.normalize("NFC", s)
def read(p):
    try:
        with open(os.path.join(root, p), encoding="utf-8") as f: return nfc(f.read())
    except FileNotFoundError: return None
def git(*a): return subprocess.run(["git", "-C", root, "-c", "core.quotepath=false", *a], capture_output=True, text=True).stdout
def canon(s):
    """'성공기준', '관문 0'처럼 쳐도 같은 이름으로 본다."""
    k = re.sub(r"관문([0-3])", lambda m: "관문" + "⓪①②③"[int(m.group(1))], re.sub(r"\s+", "", unicodedata.normalize("NFC", s)))
    return {x.replace(" ", ""): x for x in ("관문 ⓪", "설계 확인", "관문 ①", "관문 ②", "관문 ③", "성공 기준")}.get(k, unicodedata.normalize("NFC", s).strip())
h = read(".claude/handoff/인계.md")
if h is None: print("인계 파일이 없어 비교하지 못했습니다"); sys.exit(1)
h = re.sub(r"<!--.*?-->", "", h, flags=re.S)
row = lambda k: (re.search(rf"^\|\s*{k}\s*\|(.*)\|\s*$", h, re.M) or [None, ""])[1].strip()
out = []
def add(k, a, b, same): out.append((k, a or "적지 않음", b or "없음", "같음" if same else "**다름**"))
head = git("rev-parse", "-q", "--verify", "HEAD").strip()
rev, none = harness_lib.handoff_rev(row("Git"))
same = (bool(rev) or none) and harness_lib.git_handoff_ok(root, rev)[0]   # 인계 검사와 같은 규칙
if not head: same = none and not rev  # 아직 커밋이 하나도 없는 저장소
add("마지막 커밋", rev or ("없음" if none else ""), head[:7], same)
dirty = [x for x in git("status", "--porcelain", "-z", "-uall").split("\0") if len(x) > 3 and not x.endswith("승인기록.md")]
m = re.search(r"커밋 안 한 파일\s*[:：]\s*(\S+)", row("Git"))
add("커밋 안 한 파일", m.group(1) if m else "", f"{len(dirty)}개" if dirty else "없음", bool(m) and (m.group(1).startswith("없음") != bool(dirty)))
st = ((read(".claude/state/status") or "").strip().splitlines() or [""])[0].strip("`* ")
add("상태", row("상태"), st, row("상태").split()[:1] == st.split()[:1])
last = {}
for x in (read(".claude/handoff/승인기록.md") or "").splitlines():
    v = [y.strip() for y in x.lstrip("- ").split("|")]
    if x.startswith("- ") and len(v) >= 3: last[canon(v[1])] = (canon(v[1]), v[2])
names = re.findall(r"(관문\s*[⓪①②③0-3]|설계\s*확인|성공\s*기준|제출 전|문제 확정)(?=[^·|]*?\d{4}-\d\d-\d\d)", row("통과한 관문"))
real = [a for a, b in last.values() if b == "승인"]
add("통과한 관문", ", ".join(names) or "없음", ", ".join(real) or "없음", all(last.get(canon(x), ("", ""))[1] == "승인" for x in names))
u = (read(".claude/handoff/사용자지시.md") or "").splitlines()
k = re.search(r"(\d+)\s*줄까지", row("반영한 지시")); n = int(k.group(1)) if k else 0
rest = [i for i, x in enumerate(u[n:], n + 1) if x.startswith("> ") and x[2:].strip()]
add("반영한 내 말", f"{n}줄까지", f"안 한 말 {len(rest)}줄" + (f" ({rest[0]}줄부터)" if rest else ""), not rest)
sec = re.search(r"^##\s+2\..*?$(.*?)(?=^##\s|\Z)", h, re.M | re.S)
try: IGN = json.load(open(os.path.join(root, ".claude/harness.json"), encoding="utf-8")).get("ignore", [])
except Exception: IGN = []
found = harness_lib.next_files(root, sec.group(1) if sec else "", IGN)   # 인계 검사와 같은 판정. 여기서는 이름만 적은 것도 찾았으면 있음으로 본다
paths = [p for p, _, _ in found]
gone = [p for p, k, _ in found if k == "없음"]
named = [f"{p} → {w}" for p, k, w in found if k in ("이름만", "여럿")]
real = ("없는 파일: " + ", ".join(gone)) if gone else "모두 있음" if paths else "확인할 것 없음"
add("다음에 할 파일", ", ".join(paths) or "파일 없음", real + (" (경로 없이 이름만 적음: " + "; ".join(named) + ")" if named else ""), not gone)
print("| 볼 것 | 인계 | 실제 | 결과 |\n|---|---|---|---|")
for r in out: print("| " + " | ".join(r) + " |")
diff = [r for r in out if r[3] != "같음"]
print(f"\n다른 것 {len(diff)}개." + (" 일하지 말고 이 표를 사용자에게 보여 준 뒤 지시를 기다리세요. (반영 안 한 말뿐이면 그 말부터 읽고 반영하세요.)" if diff else ""))
sys.exit(1 if diff else 0)

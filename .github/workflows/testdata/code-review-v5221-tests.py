"""code-review-v5221-tests.py -- the regression tests for code-review.yml
v5.22.1, code-review-on-ci.yml v1.1.4 and code-review-claude.yml v1.3.8
(handbook issue #339).

The conditions, functions and steps are read out of the workflows. The
conditions are evaluated; the steps run under bash and jq against a curl stub.
Nothing reaches the network and no model runs.

  A. An open or a reopen runs the codex job as `Code Review (codex)` on
     GitHub, and neither the hosted scope nor the hosted gate; a draft runs
     none of them; the Claude route, a fork head and Gitea are as before.
  B. code-review-on-ci.yml re-runs a hosted gate that waited for CI Gate:
     its failed jobs, or the whole run under REVIEW_GATE=status; a codex job
     is decided by its guard; one job that is done hides no other.
  C. The guard's CI Gate read before a frontier review carries the job's
     token, from a 0600 header file that is removed after it.
  D. code-review-claude.yml: under REVIEW_GATE=status a green run whose
     commit status `Code Review` is not success is re-run whole; with
     REVIEW_GATE unset nothing changes.
  E. The hosted gate, which reads CI Gate, has `checks: read`.
  F. code-review-claude.yml's not-code filter takes out a not-code section
     only: a file with a quoted name after one stays in the diff.
  G. LOCAL: code-review-claude.yml: under REVIEW_GATE=status a hosted job that
     ended `success` backs the bot's marker, and with it unset only `failure`
     does; an APPROVED verdict stops the re-check before the review.
  H. LOCAL: failure-issue.yml updates and closes only its own issue: the
     title, the author and the marker of the workflow and the ref.
  I. LOCAL: the gate's job fails when its commit status is not posted, a
     pending one too. A job that stopped before its gate step posts one
     pending status, and none on a head the guard found approved.
  J. LOCAL: the title and description a reviewer reads are the first 32768
     bytes; a long description does not fail the step, a failed jq does.
  K. LOCAL: needs-owner taken off starts a round on both routes; any other
     label taken off, or needs-owner added, starts none.
  Q. LOCAL: the merge queue passes, by the gate's own lines, a change the
     gate passes without a review; anything else needs an approval.
  L. LOCAL: the two no-code approvals of the guard, a trusted head's and a
     dependency update's, wait for CI Gate alike, and on-ci re-runs both.
  W. Wiring: the versions, the changelog, the README rows, Docs Gate, and
     cr_split takes this suite as a template suite.

Run: python3 -I code-review-v5221-tests.py [workflow]
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import textwrap

HERE = pathlib.Path(__file__).resolve().parent
WORKFLOW = pathlib.Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE.parent / "code-review.yml"
SRC = WORKFLOW.read_text()
OC = (WORKFLOW.parent / "code-review-on-ci.yml").read_text()
CL = (WORKFLOW.parent / "code-review-claude.yml").read_text()
FI = (WORKFLOW.parent / "failure-issue.yml").read_text()  # LOCAL: part H
FAILS = []
GH, GITEA = "https://github.com", "https://gitea.example.test"
REQUIRED = "Code Review (codex)"
GUARD = "Check the container, the request, the head and any standing verdict"
GATE = "Require a Codex approval of the head, or a no-review change"
H = "a" * 40


def check(ok, what, got=""):
    print(("ok   " + what) if ok else f"FAIL {what} {got}")
    if not ok:
        FAILS.append(what)


def once(pattern, text, what):
    found = re.findall(pattern, text, re.S)
    if len(found) != 1:
        print(f"FATAL: {what}: found {len(found)} times, want 1")
        sys.exit(9)
    return found[0]


def job(src, name):
    return once(r"\n  " + re.escape(name) + r":\n(.*?)(?=\n  [a-z][a-z0-9-]*:\n|\Z)", src, f"the job '{name}'") + "\n"


def step_run(text, name):
    st = once(r"\n      - name: " + re.escape(name) + r"\n(.*?)(?=\n      - (?:name|uses): |\Z)", text, f"the step '{name}'")
    return textwrap.dedent(once(r"\n        run: \|\n((?:          [^\n]*\n|\n)+)", "\n" + st + "\n", f"the run of '{name}'"))


def fn(run, name):
    return once(r"(?:^|\n)(" + name + r"\(\) \{[^\n]*\n.*?\n\}\n)", run, f"{name}()")


def bash(script, env, stub):
    e = {"PATH": f"{stub}:{os.environ['PATH']}", "HOME": os.environ.get("HOME", "/")}
    p = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env={**e, **env}, timeout=120, check=False)
    return p.returncode, p.stdout + p.stderr


def curl_stub(d, routes):
    """curl on PATH: routes [[method, url regex, status, body]], first match. Logs method, url, and the header file's text and mode."""
    b = pathlib.Path(d, "bin")
    b.mkdir(exist_ok=True)
    pathlib.Path(d, "routes.json").write_text(json.dumps(routes))
    pathlib.Path(d, "calls.jsonl").write_text("")
    (b / "curl").write_text("#!/usr/bin/env python3\n" + r'''
import json, os, re, stat, sys
a, d = sys.argv[1:], os.environ["STUB_DIR"]
m, url, out, hdr, mode, i = "GET", "", None, "", "", 0
while i < len(a):
    x = a[i]
    if x == "-X": m = a[i + 1]; i += 1
    elif x == "-o": out = a[i + 1]; i += 1
    elif x == "-H":
        if a[i + 1].startswith("@"):
            try:
                hdr = open(a[i + 1][1:]).read(); mode = oct(stat.S_IMODE(os.stat(a[i + 1][1:]).st_mode))
            except OSError:
                hdr = "MISSING"
        i += 1
    elif x.startswith("https://"): url = x
    i += 1
with open(f"{d}/calls.jsonl", "a") as f:
    f.write(json.dumps({"m": m, "url": url, "hdr": hdr, "mode": mode, "args": a}) + "\n")
st, body = 404, "{}"
for rm, rx, s, b in json.load(open(f"{d}/routes.json")):
    if rm == m and re.search(rx, url):
        st, body = s, json.dumps(b); break
if out: open(out, "w").write(body)
else: sys.stdout.write(body)
if "-w" in a: sys.stdout.write(str(st))
elif "-fsS" in a and not 200 <= st < 300: sys.exit(22)
''')
    (b / "curl").chmod(0o755)
    (b / "sleep").write_text("#!/bin/sh\nexit 0\n")
    (b / "sleep").chmod(0o755)
    return str(b)


def calls(d):
    return [json.loads(l) for l in pathlib.Path(d, "calls.jsonl").read_text().splitlines()]


def posts(d):
    return [c["url"].split("/repos/o/r", 1)[1] for c in calls(d) if c["m"] == "POST"]


def gh_eval(text, ctx, status="success"):
    """A GitHub expression of the forms these jobs use, evaluated against ctx. LOCAL: status is the job's so far."""
    def look(path):
        v = ctx
        for part in path.split("."):
            if part == "*":
                continue
            v = v.get(part, "") if isinstance(v, dict) else [x.get(part, "") for x in v] if isinstance(v, list) else ""
        return v
    toks = re.findall(r"'[^']*'|&&|\|\||==|!=|!|\(|\)|,|[A-Za-z_][A-Za-z0-9_.*:-]*", text)
    out = []
    for i, k in enumerate(toks):
        nxt = toks[i + 1] if i + 1 < len(toks) else ""
        if k == "&&": out.append(" and ")
        elif k == "||": out.append(" or ")
        elif k == "!": out.append(" not ")
        elif k in ("==", "!=", "(", ")", ","): out.append(f" {k} ")
        elif k in ("true", "false"): out.append(k.title())  # LOCAL: a literal, not a property
        elif k.startswith("'"): out.append(repr(k[1:-1]))
        elif nxt == "(" and k in ("always", "cancelled", "failure", "contains", "startsWith"): out.append(f"F_{k}")
        else: out.append(repr(look(k)))
    return eval("".join(out), {"F_always": lambda: True, "F_cancelled": lambda: status == "cancelled", "F_failure": lambda: status == "failure",
                               "F_contains": lambda a, b: b in a, "F_startsWith": lambda a, b: str(a).startswith(b)})


# ---- A: an open and a reopen run the codex job ---------------------------
def expr(name, key):
    j = "\n" + job(SRC, name)
    m = re.search(r"\n    " + key + r": >-\n((?:      [^\n]*\n)+)", j)
    if not m:
        m = re.search(r"\n    " + key + r": ([^\n]+)\n", j)
    text = " ".join(l.strip() for l in m.group(1).splitlines() if not l.strip().startswith("#")) if m else ""
    return re.sub(r"^\$\{\{|\}\}$", "", text.strip()).strip()


EX = {(j, k): expr(j, k) for j, k in (("scope", "if"), ("review", "if"), ("review", "name"), ("gate", "if"), ("gate", "name"))}
check(all(EX.values()), "A0 the five conditions are read", EX)


def ran(action, label="", server=GH, route="codex", same=True, draft=False, labels=()):
    """{job: the name it carries} of scope, review and gate for one event."""
    ctx = {"github": {"server_url": server, "event_name": "pull_request_target", "repository": "o/r",
                      "event": {"action": action, "label": {"name": label},
                                "pull_request": {"draft": draft, "state": "open", "labels": [{"name": n} for n in labels],
                                                 "head": {"repo": {"full_name": "o/r" if same else "x/r"}}}}},
           "needs": {"runner": {"outputs": {"route": route, "codex_runner": "present"}}, "review": {"result": "skipped"},
                     "scope": {"result": "success", "outputs": {"code": "true", "trusted": "true", "skip": "", "row": "true"}}}}
    out = {}
    for j in ("scope", "review", "gate"):
        if gh_eval(EX[j, "if"], ctx):
            out[j] = gh_eval(EX[j, "name"], ctx) if j != "scope" else "scope"
    return out


HOSTED = {"scope": "scope", "gate": REQUIRED}
for act in ("opened", "reopened", "synchronize", "ready_for_review"):
    for lbs in ((), ("code-review", "task:ready")):
        got = ran(act, labels=lbs)
        check(got == {"review": REQUIRED}, f"A1 {act}, labels {list(lbs)}: the codex job alone runs, as `{REQUIRED}`", got)
    check(ran(act, draft=True) == {}, f"A2 {act} on a draft: neither the codex job nor the hosted scope and gate", ran(act, draft=True))  # LOCAL
    check(ran(act, route="claude") == HOSTED, f"A3 {act} on the Claude route: the hosted scope and gate", ran(act, route="claude"))
    check(ran(act, same=False) == HOSTED, f"A4 {act} on a fork head: the hosted scope and gate, never the codex job", ran(act, same=False))
for act, lb in (("labeled", "effort:high"), ("labeled", "ci:full"), ("unlabeled", "code-review")):
    check(ran(act, lb) == HOSTED, f"A5 {act} {lb} still starts no codex job", ran(act, lb))
got = ran("opened", server=GITEA, labels=("code-review", "task:ready"))
check("review" in got and "gate" in got and got["gate"] == REQUIRED, "A6 Gitea: an open runs the review and the gate, as before", got)
guard = step_run(job(SRC, "review"), GUARD)
start = once(r"case \"\$\{EVENT_ACTION\}:\$\{EVENT_LABEL\}\" in\n( *ready_for_review:\*[^\n]*)\n", guard, "the guard's round events")
check('echo "skip=draft" >> "$GITHUB_OUTPUT"; exit 0;' in guard and f"\n      - name: {GATE}\n" in job(SRC, "review"),
      "A2 the guard ends a draft with skip=draft, and the job's own gate step decides the check")
check("|opened:*" in start and "|reopened:*" in start, "A7 the guard starts a round on an open and a reopen", start)
# LOCAL: the gate alone posts the success status.
check("cr_status success" not in job(SRC, "norunner") and "cr_status pending" in job(SRC, "norunner"),
      "A8 the routing job posts no success status, only pending")
# LOCAL: the routing job's status is written before the gate's.
gate_needs = re.findall(r"[a-z-]+", once(r"\n    needs: \[([^\]\n]*)\]\n", "\n" + job(SRC, "gate"), "the gate's needs"))
check("norunner" in gate_needs and EX["gate", "if"].startswith("always() "),
      "A9 the gate waits for the routing job, and runs when that job is skipped or failed", f"({gate_needs} {EX['gate', 'if'][:40]!r})")

# ---- B: code-review-on-ci.yml re-runs a waiting hosted gate --------------
oj = job(OC, "rerun")
ORUN = step_run(oj, "Re-run the Code Review runs that waited for CI Gate")
genv = dict(re.findall(r"\n      ((?:GUARD|GATE)_STEP): ([^\n]+)", oj))
check(genv == {"GUARD_STEP": GUARD, "GATE_STEP": GATE}, "B0 on-ci names the guard step and the gate step", genv)
check(f"\n      - name: {GATE}\n" in "\n" + job(SRC, "gate") and f"\n      - name: {GUARD}\n" not in "\n" + job(SRC, "gate"),
      "B0 the hosted gate has the gate step and no guard step")
GATE_CI = once(r"fail \"(\[ci-gate\] all [^\n\"]*)\"\n", job(SRC, "gate"), "the hosted gate's CI Gate message")
GATE_ANN = "Code Review (codex): " + GATE_CI.replace("$n", "2").replace("$EVENT_SHA", H).replace("$ci", "pending")
PENDING = f"review-round outcome=gate-pending (exit 3): the commit status Code Review stays pending on {H}"
GUARD_ANN = f"[ci-gate] CI Gate on {H} is pending"


def jb(jid, conclusion, *steps, status="completed"):
    return {"id": jid, "status": status, "conclusion": conclusion,
            "steps": [{"name": n, "status": "completed" if c else "in_progress", "conclusion": c} for n, c in steps]}


def on_ci(jobs, anns, run_status="completed", attempt=1, wait="0"):
    """The whole step: PR 7, one run 12 on the head with these jobs; anns {job id: [messages]}."""
    with tempfile.TemporaryDirectory() as d:
        stub = curl_stub(d, [
            ["GET", r"/commits/[0-9a-f]+/check-runs\?", 200, {"check_runs": [
                {"id": 1, "name": "CI Gate", "status": "completed", "conclusion": "success", "app": {"slug": "github-actions"}}]}],
            ["GET", r"/commits/[0-9a-f]+/pulls", 200, [{"number": 7, "state": "open", "head": {"sha": H}}]],
            ["GET", r"/workflows/code-review\.yml/runs", 200, {"workflow_runs": [
                {"id": 12, "run_number": 2, "display_title": f"Code Review: PR #7 into main at {H}", "status": run_status, "run_attempt": attempt}]}],
            ["GET", r"/runs/12/jobs", 200, {"jobs": jobs}],
            *[["GET", rf"/check-runs/{k}/annotations", 200, [{"message": m} for m in v]] for k, v in anns.items()],
            ["GET", r"/annotations", 200, []],
            ["POST", r"/runs/12/rerun", 201, {}]])
        rc, out = bash(ORUN, {**genv, "HEAD_SHA": H, "API": "https://api.test/repos/o/r", "RERUN_WAIT": wait,
                              "RERUN_MAX_ATTEMPT": "5", "POLL": "1", "STUB_DIR": d,
                              "GH_TOKEN": "t"}, stub)
        return rc, posts(d), out


FAILED, WHOLE = "/actions/runs/12/rerun-failed-jobs", "/actions/runs/12/rerun"
SKIPPED = {"id": 80, "status": "completed", "conclusion": "skipped", "steps": []}
for what, jobs, anns, rc_want, want in (
        ("the hosted gate waited (a change with no code)", [SKIPPED, jb(81, "failure", (GATE, "failure"))], {81: [GATE_ANN]}, 0, [FAILED]),
        ("the same under REVIEW_GATE=status, green", [SKIPPED, jb(81, "success", (GATE, "success"))], {81: [GATE_ANN, PENDING]}, 0, [WHOLE]),
        ("the Claude route: its guard is done, the hosted gate waited", [jb(82, "success", (GUARD, "success")), jb(81, "failure", (GATE, "failure"))],
         {81: [GATE_ANN]}, 0, [FAILED]),
        ("the hosted gate failed for another reason", [jb(81, "failure", (GATE, "failure"))], {81: ["Code Review (codex): no approval"]}, 0, []),
        ("the hosted gate is green", [jb(81, "success", (GATE, "success"))], {}, 0, []),
        ("green under REVIEW_GATE=status for another reason", [jb(81, "success", (GATE, "success"))],
         {81: ["Code Review (codex): no approval", PENDING]}, 0, []),
        ("the codex job's guard waited, as before", [jb(83, "failure", (GUARD, "failure"), (GATE, "skipped"))], {83: [GUARD_ANN]}, 0, [FAILED]),
        ("the codex job is past its guard and still reviews", [jb(83, None, (GUARD, "success"), (GATE, None), status="in_progress")], {}, 0, [])):
    rc, got, out = on_ci(jobs, anns)
    check(rc == rc_want and got == want, f"B1 {what} -> {want or 'nothing re-run'}", f"({rc} {got} {out[-300:]!r})")
rc, got, out = on_ci([jb(81, "failure", (GATE, "failure"))], {81: [GATE_ANN]}, attempt=5)
check(rc == 1 and got == [] and "attempt 5" in out, "B2 the attempt cap holds for the hosted gate", f"({rc} {got})")
rc, got, out = on_ci([jb(81, "failure", (GATE, "failure"))], {81: [GATE_ANN]}, run_status="in_progress")
check(rc == 1 and got == [] and "still finishing" in out, "B3 a run that is still finishing is waited for, not re-run", f"({rc} {got})")
# LOCAL: the routing job's notice under REVIEW_GATE=status, as its fail() prints it for a CI Gate that is not green.
nrun = step_run(job(SRC, "norunner"), GUARD)
ROUTE_CI = once(r"\n *\[ \"\$ci\" = success \] \|\|\n *fail \"([^\n\"]*)\"\n", nrun, "the routing job's CI Gate message")
ROUTE_ANN = once(r"echo \"::notice::(review-round outcome=claude-route: \$\*)\"", nrun, "the routing job's notice").replace(
    "$*", ROUTE_CI.replace("$EVENT_SHA", H).replace("$ci", "pending"))
WAITED = once(r"\[ \"\$gc\" = success \] && grep -qE '([^'\n]*)' \"\$2\"", ORUN, "on-ci's pattern for a green step that waited")
check(ROUTE_CI.startswith("[ci-gate] ") and subprocess.run(["grep", "-qE", WAITED], input=ROUTE_ANN + "\n", text=True, check=False).returncode == 0,
      "B4 on-ci's pattern matches the routing job's wait notice", f"({WAITED!r} {ROUTE_ANN!r})")
with tempfile.TemporaryDirectory() as d:
    pathlib.Path(d, "job.json").write_text(json.dumps(jb(82, "success", (GUARD, "success"))))
    pathlib.Path(d, "ann.txt").write_text(ROUTE_ANN + "\n")
    pathlib.Path(d, "run.json").write_text(json.dumps({"status": "completed", "run_attempt": 1}))
    rc, out = bash("set -euo pipefail\n" + fn(ORUN, "decide") + 'cd "$D"; decide job.json ann.txt run.json\n',
                   {**genv, "RERUN_MAX_ATTEMPT": "5", "D": d}, d)
check(rc == 0 and out.strip() == "rerun-all", "B5 decide re-runs the whole run of a routing job that waited for CI Gate", f"({rc} {out!r})")

# ---- C: the guard's CI Gate read carries the token -----------------------
cib = once(r"\n(if \[ \"\$FORGE\" = github \]; then\n(?:  \( umask[^\n]*\n)?  gha \"/commits/\$EVENT_SHA/check-runs\?check_name=CI%20Gate.*?\nfi\n)", guard, "the guard's CI block")
gha = textwrap.dedent(once(r"\n( *gha\(\) \{ # GET path with the job's own token.*?\n *\}\n)", guard, "the guard's gha()"))
with tempfile.TemporaryDirectory() as d:
    stub = curl_stub(d, [["GET", r"/check-runs\?check_name=CI%20Gate", 200, {"check_runs": [
        {"id": 1, "name": "CI Gate", "status": "completed", "conclusion": "success", "completed_at": "2026-01-01T00:00:00Z", "app": {"slug": "github-actions"}}]}]])
    lib = 'die() { echo "::error::$*"; exit 1; }\ndesigned_exit() { echo "EXIT $*"; exit 1; }\nhandoff() { echo "HANDOFF $*"; exit 1; }\n'
    cgs = textwrap.dedent(once(r"\n( *ci_gate_state\(\) \{.*?\n *\}\n)", guard, "ci_gate_state()"))
    rc, out = bash("set -euo pipefail\numask 022\n" + lib + cgs + gha + cib + "echo ROUND-STARTS\n",
                   {"FORGE": "github", "WORK": d, "EVENT_SHA": H, "PR_NUM": "7", "GITHUB_OUTPUT": f"{d}/out",
                    "GITHUB_REPOSITORY": "o/r", "GITHUB_API_URL": "https://api.github.com", "REPO_API": "https://api.github.com/repos/o/r",
                    "CODEX_MASTER": f"{d}/m", "STUB_DIR": d,
                    "ACTIONS_TOKEN": "tok-c"}, stub)
    cs = calls(d)
    check(rc == 0 and "ROUND-STARTS" in out and len(cs) == 1 and cs[0]["hdr"] == "Authorization: Bearer tok-c\n",
          "C1 the read of CI Gate sends the job's token", f"({rc} {[(c['url'], c['hdr']) for c in cs]} {out[-300:]!r})")
    check(all(c["mode"] == "0o600" and "tok-c" not in " ".join(c["args"]) for c in cs) and not pathlib.Path(d, "gha.hdr").exists(),
          "C2 the token is in a 0600 header file, never an argument, and the file is removed", str([c["mode"] for c in cs]))

# ---- D: the commit status is refreshed after a Claude approval -----------
fj = job(CL, "finish")
FRUN = step_run(fj, "Re-run the required check, or report why Claude gave no verdict")
check("\n      REVIEW_GATE: ${{ vars.REVIEW_GATE }}\n" in fj and re.search(r"\n      statuses: read\b", fj) is not None,
      "D0 the finish job reads REVIEW_GATE and may read commit statuses")


def finish(gate, statuses, code=200, conclusion="success", post=201):
    with tempfile.TemporaryDirectory() as d:
        run = {"id": 12, "run_number": 4, "status": "completed", "conclusion": conclusion, "display_title": "Code Review: PR #7 into main at x"}
        stub = curl_stub(d, [["GET", r"/workflows/code-review\.yml/runs", 200, {"workflow_runs": [run]}],
                             ["GET", r"/commits/" + H + r"/statuses", code, statuses], ["POST", r"/runs/12/rerun", post, {}],
                             ["GET", r"/issues/7/comments", 200, []], ["POST", r"/issues/7/comments", 201, {}]])
        rc, out = bash(FRUN, {"REPO_API": "https://api.github.com/repos/o/r", "PR_NUM": "7", "EVENT_SHA": H, "RUN_URL": "https://x/run",
                              "WAIT_RESULT": "success", "WAIT_STATE": "review", "WAIT_WHY": "", "CLAUDE_RESULT": "success", "CLAUDE_VERDICT": "APPROVE",
                              "CLAUDE_WHY": "", "CAUSE": "selected", "GITHUB_RUN_ID": "99", "GITHUB_REPOSITORY": "o/r", "DEFAULT_BRANCH": "main",
                              "ROUND_RUN": "11", "WAIT_NOTES": "", "RUN_WAIT": "0", "REVIEW_GATE": gate, "STUB_DIR": d,
                              "GH_TOKEN": "t"}, stub)
        return rc, posts(d), any("/statuses" in c["url"] for c in calls(d)), out


def cs_(i, state, context="Code Review"):
    return {"id": i, "context": context, "state": state}


for what, sts, code, want in (("pending", [cs_(5, "pending")], 200, [WHOLE]), ("absent", [cs_(5, "success", "other")], 200, [WHOLE]),
                              ("unreadable", {}, 403, [WHOLE]), ("success", [cs_(5, "success"), cs_(4, "pending")], 200, []),
                              ("pending after an older success", [cs_(4, "success"), cs_(6, "pending")], 200, [WHOLE])):
    rc, got, _, out = finish("status", sts, code)
    check(rc == 0 and got == want, f"D1 REVIEW_GATE=status, a green run, the status {what} -> {want or 'nothing re-run'}", f"({rc} {got} {out[-300:]!r})")
rc, got, read, out = finish("", [cs_(5, "pending")])
check(rc == 0 and got == [] and not read and "is green" in out, "D2 REVIEW_GATE unset: a green run ends it, no status read", f"({rc} {got} {out[-300:]!r})")
rc, got, _, out = finish("status", [cs_(5, "pending")], conclusion="failure")
check(rc == 0 and got == [FAILED], "D3 a red run re-runs its failed jobs, as before", f"({rc} {got})")
rc, got, _, out = finish("status", [cs_(5, "pending")], post=403)
check(rc == 1 and got == [WHOLE, "/issues/7/comments"], "D4 a re-run that is refused is reported on the pull request, red", f"({rc} {got} {out[-300:]!r})")

# ---- E: the hosted gate may read CI Gate ---------------------------------
gj = "\n" + job(SRC, "gate")
perms = once(r"\n    permissions:\n((?:      [^\n]*\n)+)", gj, "the gate's permissions")
check("/check-runs?check_name=CI%20Gate" in gj and re.search(r"^      checks: read\b", perms, re.M) is not None, "E1 the hosted gate reads CI Gate and has checks: read", perms)

# ---- F: the not-code filter keeps a quoted header's section --------------
AWK = once(r"\n( *awk -v list=\"\$CW/notcode\" 'BEGIN .*? 2> \"\$CW/nnot\")", CL, "the not-code filter")


def sect(a, b, mark):
    return f"diff --git {a} {b}\nindex 1..2 100644\n--- {a}\n+++ {b}\n@@ -1 +1 @@\n-old {mark}\n+new {mark}\n"


DOC, DOC2 = sect("a/README.md", "b/README.md", "doc"), sect("a/docs/x.md", "b/docs/x.md", "doc2")
QUOTED = sect('"a/caf\\303\\251.go"', '"b/caf\\303\\251.go"', "quoted")
QOLD, QNEW = sect('"a/caf\\303\\251.go"', "b/y.go", "qold"), sect("a/README.md", '"b/caf\\303\\251.go"', "qnew")
PLAIN = sect("a/main.go", "b/main.go", "plain")
for what, secs, want in (("a quoted code file after a not-code file", (DOC, QUOTED, PLAIN), (QUOTED, PLAIN)),
                         ("a quoted code file after two not-code files, last in the diff", (PLAIN, DOC, DOC2, QUOTED), (PLAIN, QUOTED)),
                         ("a rename from a quoted name after a not-code file", (DOC, QOLD), (QOLD,)),
                         ("a rename from a not-code name to a quoted one", (DOC2, QNEW), (QNEW,)),
                         ("a not-code file after a quoted code file", (QUOTED, DOC, PLAIN), (QUOTED, PLAIN)),
                         ("no quoted name, as before", (DOC, PLAIN, DOC2), (PLAIN,))):
    with tempfile.TemporaryDirectory() as d:
        pathlib.Path(d, "data").mkdir()
        pathlib.Path(d, "data/change.diff").write_text("".join(secs))
        pathlib.Path(d, "notcode").write_text("README.md\ndocs/x.md\n")
        rc, out = bash(AWK, {"CW": d}, d)
        got, n = pathlib.Path(d, "data/code.diff").read_text(), pathlib.Path(d, "nnot").read_text().strip()
        check(rc == 0 and got == "".join(want) and n == str(len(secs) - len(want)), f"F1 {what}: every code section stays, the not-code ones go",
              f"({rc} {n} {got!r} {out[-200:]!r})")

# ---- G ---- LOCAL: the marker's backing job, and the verdict re-check -----
WJ = job(CL, "wait")
WAIT = step_run(WJ, "Wait for the Codex verdict or its unavailable marker")
BACKS = once(r"\n( *if jq -e [^\n]*'any\(\.jobs\[\]\?;.*?\n *fi\n)", WAIT, "the marker's backing-job check")
check("\n          REVIEW_GATE: ${{ vars.REVIEW_GATE }}\n" in once(r"(\n        env:\n.*?\n)        run: \|\n", WJ, "the wait step's env"),
      "G0 the wait step reads REVIEW_GATE")


def backs(gate, conclusion, name=REQUIRED, labels=("ubuntu-latest",), step=GUARD):
    """What the check makes of one job: `yes` when it backs the marker."""
    jobs = json.dumps({"jobs": [{"name": name, "labels": list(labels), "conclusion": conclusion, "steps": [{"name": step}]}]})
    env = {"jobs": jobs, **({} if gate is None else {"REVIEW_GATE": gate})}
    with tempfile.TemporaryDirectory() as d:
        rc, out = bash("set -euo pipefail\nhosted=no\nfor id in 1; do\n" + BACKS + 'done\necho "hosted=$hosted"\n', env, d)
    return out.strip().removeprefix("hosted=") if rc == 0 else f"rc {rc}: {out[-300:]}"


for gate, conclusion, want in (("status", "success", "yes"), ("status", "failure", "yes"), ("status", "cancelled", "no"), ("status", None, "no"),
                               (None, "success", "no"), (None, "failure", "yes"), ("", "success", "no"), ("", "failure", "yes"),
                               ("other", "success", "no")):
    got = backs(gate, conclusion)
    check(got == want, f"G1 REVIEW_GATE {'unset' if gate is None else repr(gate)}, a hosted job that ended {conclusion}: backs the marker: {want}", got)
for what, kw in (("a codex runner's job", {"labels": ("self-hosted", "codex")}), ("another job", {"name": "Lint"}), ("a job with no guard step", {"step": GATE})):
    got = backs("status", "success", **kw)
    check(got == "no", f"G2 REVIEW_GATE=status: {what} that ended success never backs the marker", got)

FETCH = step_run(job(CL, "review-claude"), "Read the change")
RECHECK = once(r"\n(if jq -e --arg u \"\$REVIEWER\" .*?\nfi\n)", FETCH, "the verdict re-check")
for what, rv, stops in (("APPROVED", {}, True), ("CHANGES_REQUESTED", {"state": "CHANGES_REQUESTED"}, True), ("DISMISSED", {"state": "DISMISSED"}, True),
                        ("COMMENTED", {"state": "COMMENTED"}, False), ("APPROVED on another head", {"commit_id": "b" * 40}, False),
                        ("APPROVED by another account", {"user": {"login": "someone"}}, False)):
    with tempfile.TemporaryDirectory() as d:
        rc, out = bash("set -euo pipefail\n" + RECHECK + "echo REVIEWS\n",
                       {"REVIEWER": "rev", "EVENT_SHA": H, "GITHUB_OUTPUT": f"{d}/out",
                        "rv": json.dumps([{"user": {"login": "rev"}, "commit_id": H, "state": "APPROVED", "body": "", **rv}])}, d)
        done = pathlib.Path(d, "out").read_text() if pathlib.Path(d, "out").exists() else ""
    check(rc == 0 and ("REVIEWS" not in out) == stops and (done == "verdict=reviewed\n") == stops,
          f"G3 a verdict {what}: the re-check {'stops the review' if stops else 'lets the review run'}", f"({rc} {out[-300:]!r})")

# ---- H ---- LOCAL: failure-issue.yml writes to its own issue only ---------
FSTEP = step_run(job(FI, "issue"), "Open, update or close the workflow's one failure issue")
BOT = "github-actions[bot]"
WF_NAME, REF = "CodeQL", "main"
RED, GREEN = {"analyze": {"result": "failure", "outputs": {}}}, {"analyze": {"result": "success", "outputs": {}}}


def failure_issue(needs, issues, workflow=WF_NAME, ref=REF, title=""):
    """The whole step against a stub gh: (exit code, [write calls {m, path, fields, body}], output)."""
    with tempfile.TemporaryDirectory() as d:
        b = pathlib.Path(d, "bin")
        b.mkdir()
        pathlib.Path(d, "issues.json").write_text(json.dumps(issues))
        pathlib.Path(d, "calls.jsonl").write_text("")
        (b / "gh").write_text("#!/usr/bin/env python3\n" + r"""
import json, os, sys
a, d = sys.argv[1:], os.environ["STUB_DIR"]
assert a[0] == "api", a
m, path, fields, body, i = None, "", [], None, 1
while i < len(a):
    if a[i] == "-X": m = a[i + 1]; i += 1
    elif a[i] == "-f": fields.append(a[i + 1]); i += 1
    elif a[i] == "--jq": i += 1
    elif a[i] == "--input": body = json.load(sys.stdin); i += 1
    elif a[i] != "--paginate": path = a[i].removeprefix("repos/o/r")
    i += 1
m = m or ("POST" if fields or body is not None else "GET")
if m != "GET":
    with open(f"{d}/calls.jsonl", "a") as f:
        f.write(json.dumps({"m": m, "path": path, "fields": fields, "body": body}) + "\n")
    if path == "/issues": print(50)
elif path.startswith("/issues?"): print(open(f"{d}/issues.json").read())
elif path.startswith("/milestones?"): print("[]")
elif path.endswith("/labels"): print("main-fix\ntask:ready")
""")
        (b / "gh").chmod(0o755)
        rc, out = bash(FSTEP, {"GH_TOKEN": "t", "REPO": "o/r", "WORKFLOW": workflow, "EVENT": "schedule", "REF_NAME": ref, "SHA": H,
                               "NEEDS_JSON": json.dumps(needs), "GATE_JOB": "", "MILESTONE_TITLE": "Dev complete", "ISSUE_TITLE": title,
                               "ISSUE_LABELS": "main-fix task:ready", "RUN_URL": "https://x/run", "STUB_DIR": d}, str(b))
        return rc, calls(d), out


def issue_(number, body, login=BOT, workflow=WF_NAME, ref=REF, **kw):
    return {"number": number, "title": f"[failure-issue] {workflow} failed on {ref}", "user": {"login": login}, "body": body, **kw}


def opened(workflow=WF_NAME, ref=REF):
    """The body of the issue a failed run opens when there is none."""
    rc, w, out = failure_issue(RED, [], workflow, ref)
    got = [c["body"]["body"] for c in w if (c["m"], c["path"]) == ("POST", "/issues")]
    check(rc == 0 and len(w) == len(got) == 1, f"H0 a failed run of {workflow!r} on {ref!r} with no open issue opens one", f"({rc} {w} {out[-300:]!r})")
    return got[0] if got else ""


OWN = opened()
MARK = OWN.split("\n")[0]
check(re.fullmatch(r"<!-- failure-issue: [A-Za-z0-9+/=]+ -->", MARK) is not None and "The schedule run of CodeQL" in OWN,
      "H0 the body starts with the hidden marker line", repr(OWN[:200]))
MARKS = [MARK]
for wf, ref in (("Fuzz", REF), (WF_NAME, "release"), ("CodeQL --> x", REF), (WF_NAME, "a-->b"), ("CodeQL main", ""), ("", "CodeQL main")):
    MARKS.append(opened(wf, ref).split("\n")[0])
check(len(set(MARKS)) == len(MARKS) and all(re.fullmatch(r"<!-- failure-issue: [A-Za-z0-9+/=]+ -->", m) for m in MARKS),
      "H0 each workflow and ref has its own marker, and no name ends the comment early", MARKS)

for what, other in (("by another author", issue_(7, "text", "someone")),
                    ("by another author, with the marker", issue_(7, OWN, "someone")),
                    ("by a deleted account, with the marker", {**issue_(7, OWN), "user": None}),
                    ("by the bot with no marker", issue_(7, OWN.split("\n", 1)[-1])),
                    ("by the bot with no body", issue_(7, None)),
                    ("by the bot with another workflow's marker", issue_(7, OWN.replace(MARK, MARKS[1]))),
                    ("by the bot with another ref's marker", issue_(7, OWN.replace(MARK, MARKS[2]))),
                    ("by the bot with the marker below the first line", issue_(7, "text\n" + OWN)),
                    ("that is a pull request", issue_(7, OWN, pull_request={"url": "x"}))):
    rc, w, out = failure_issue(RED, [other])
    check(rc == 0 and [(c["m"], c["path"]) for c in w] == [("POST", "/issues")] and w[0]["body"]["body"].startswith(MARK + "\n"),
          f"H1 a failed run and an issue with the title {what}: it is not touched, a new one is opened", f"({rc} {w} {out[-300:]!r})")
    rc, w, out = failure_issue(GREEN, [other])
    check(rc == 0 and w == [], f"H2 a green run and an issue with the title {what}: nothing is written", f"({rc} {w} {out[-300:]!r})")

OTHER = issue_(7, "text", "someone")
for what, wf, ref, own in (("its own issue", WF_NAME, REF, OWN), ("its own issue, the lines ended by CR LF", WF_NAME, REF, OWN.replace("\n", "\r\n")),
                           ("its own issue, a workflow name with -->", "CodeQL --> x", REF, opened("CodeQL --> x", REF))):
    listed = [{**OTHER, "title": issue_(0, "", workflow=wf, ref=ref)["title"]}, issue_(9, own, workflow=wf, ref=ref)]
    rc, w, out = failure_issue(RED, listed, wf, ref)
    new = next((c["body"]["body"] for c in w if c["m"] == "PATCH"), "")
    check(rc == 0 and [(c["m"], c["path"]) for c in w] == [("PATCH", "/issues/9"), ("POST", "/issues/9/comments")]
          and new.split("\n")[0] == own.split("\n")[0].rstrip("\r"),
          f"H3 a failed run updates {what}, and the new body keeps the marker", f"({rc} {w} {out[-300:]!r})")
    rc, w, out = failure_issue(GREEN, [listed[0], {**listed[1], "body": new}], wf, ref)
    check(rc == 0 and [(c["m"], c["path"]) for c in w] == [("POST", "/issues/9/comments"), ("PATCH", "/issues/9")] and "state=closed" in w[1]["fields"],
          f"H4 a green run closes {what} after that update", f"({rc} {w} {out[-300:]!r})")
rc, w, out = failure_issue(RED, [{**issue_(9, OWN), "title": "ci: budget exceeded"}], title="ci: budget exceeded")
check(rc == 0 and [c["path"] for c in w if c["m"] == "PATCH"] == ["/issues/9"], "H5 an issue with the caller's own title is found the same way", f"({rc} {w})")

# ---- I ---- LOCAL: the gate's exit code when its status is not posted -----
CRS = textwrap.dedent(once(r"\n  CR_STATUS_SH: \|\n((?:    [^\n]*\n|\n)+)", SRC, "CR_STATUS_SH"))
TRAPS = re.findall(r"\n *(trap 'cr_gate_trap [^\n]* EXIT)\n", SRC)
check(len(TRAPS) == 3 and len(set(TRAPS)) == 1, "I0 the three gate steps set the same trap", TRAPS)
for what, gate, decision, code, want, posted in (
        ("status mode, refused, the POST answers 500", "status", 3, 500, 6, 1),
        ("status mode, refused, the POST answers 403", "status", 3, 403, 6, 1),
        ("status mode, refused, the POST answers 201", "status", 3, 201, 0, 1),
        ("status mode, passed, the POST answers 500", "status", 0, 500, 6, 1),
        ("status mode, passed, the POST answers 201", "status", 0, 201, 0, 1),
        ("mode off, refused", "", 3, 500, 3, 0),
        ("mode off, refused with another code", "", 5, 500, 5, 0),
        ("mode off, passed", "", 0, 500, 0, 0)):
    with tempfile.TemporaryDirectory() as d:
        stub = curl_stub(d, [["POST", r"/statuses/" + H + "$", code, {}]])
        rc, out = bash("set -euo pipefail\n" + CRS + TRAPS[0] + f"\nexit {decision}\n",
                       {"FORGE": "github", "REVIEW_GATE": gate, "GH_API_TOKEN": "t", "EVENT_SHA": H,
                        "REPO_API": "https://api.github.com/repos/o/r", "STUB_DIR": d}, stub)
        sent = posts(d)
    said = ("::error::Code Review: cannot post the commit status" in out, "outcome=gate-pending" in out)
    check(rc == want and sent == [f"/statuses/{H}"] * posted and said == (want == 6, gate == "status" and decision != 0 and want == 0),
          f"I1 {what}: exit {want}, {'one POST' if posted else 'no POST'}", f"({rc} {sent} {out[-300:]!r})")

# LOCAL: a job that stopped before its gate step posts pending itself.
RJ = "\n" + job(SRC, "review")
STOPPED = "Post a pending status when the job stopped before its gate"
STEPS = re.findall(r"\n      - (?:name|uses): ([^\n]+)", RJ)
def step_if(name):
    st = once(r"\n      - name: " + re.escape(name) + r"\n(.*?)(?=\n      - (?:name|uses): |\Z)", RJ, f"the step '{name}'")
    m = re.search(r"(?:^|\n)        if: >-\n((?:          [^\n]*(?:\n|$))+)", st) or re.search(r"(?:^|\n)        if: ([^\n]+)", st)
    return st, " ".join(m.group(1).split())
GST, GIF = step_if(GATE)
_, SIF = step_if(STOPPED)
check(re.match(r"        id: gate\b", GST) is not None and STEPS.index(GATE) < STEPS.index(STOPPED), "I2 the step is after the gate step, whose id is gate", STEPS)
SRUN = step_run(RJ, STOPPED)


def ended(job_status, gate, approved="", mode="status", code=201, decision=0, forge="github"):
    """The end of the review job: the gate step's trap when that step ran, then the new step when its condition holds."""
    env = {"FORGE": forge, "REVIEW_GATE": mode, "GH_API_TOKEN": "t", "EVENT_SHA": H, "REPO_API": "https://api.github.com/repos/o/r", "CR_STATUS_SH": CRS}
    ctx = {"env": env, "steps": {"gate": {"outcome": gate}, "guard": {"outputs": {"approved": approved}}}}
    with tempfile.TemporaryDirectory() as d:
        stub = curl_stub(d, [["POST", r"/statuses/" + H + "$", code, {}]])
        rc, out = 0, ""
        if gate != "skipped":
            bash("set -euo pipefail\n" + CRS + TRAPS[0] + f"\nexit {decision}\n", {**env, "STUB_DIR": d}, stub)
        if gh_eval(SIF, ctx, job_status):
            rc, out = bash("set -e\n" + SRUN, {**env, "STUB_DIR": d}, stub)
        sent = posts(d)
    return rc, sent, out


ONE = [f"/statuses/{H}"]
for what, args, want in (
        ("an earlier step failed", ("failure", "skipped"), ONE),
        ("an earlier step was cancelled", ("cancelled", "skipped"), ONE),
        ("an earlier step failed, REVIEW_GATE unset", ("failure", "skipped", "", ""), []),
        ("an earlier step was cancelled, REVIEW_GATE unset", ("cancelled", "skipped", "", ""), []),
        ("an earlier step failed on a head the guard found approved", ("failure", "skipped", "true"), []),
        ("an earlier step failed, the POST answers 500", ("failure", "skipped", "", "status", 500), ONE),
        ("the gate passed", ("success", "success"), ONE),
        ("the gate passed, a later step failed", ("failure", "success"), ONE),
        ("the gate refused", ("success", "success", "", "status", 201, 3), ONE),
        ("the gate could not post", ("failure", "failure", "", "status", 500, 3), ONE),
        ("the gate passed, REVIEW_GATE unset", ("success", "success", "", ""), []),
        ("the gate refused, REVIEW_GATE unset", ("failure", "failure", "", "", 201, 3), []),
        ("Gitea, an earlier step failed", ("failure", "skipped", "", "status", 201, 0, "gitea"), [])):
    rc, sent, out = ended(*args)
    check(rc == 0 and sent == want and ("::warning::" in out) == (len(args) > 4 and args[1] == "skipped" and args[4] == 500),
          f"I3 {what}: {'one POST' if want else 'no POST'} in the job", f"({rc} {sent} {out[-300:]!r})")
with tempfile.TemporaryDirectory() as d:
    rc, out = bash("cr_status() { printf '%s|%s\\n' \"$1\" \"$3\"; }\n" + SRUN.replace('eval "$CR_STATUS_SH"\n', ""), {"EVENT_SHA": H}, d)
check(out == f"pending|{H}\n", "I4 the status is pending, on the event's head", f"({rc} {out!r})")
# The guard's three skip=reviewed ends: approved=true only for a standing approval.
SAID = re.findall(r"\n( *echo \"skip=reviewed\" >> \"\$GITHUB_OUTPUT\"\n.*?)\n *exit 0\n", guard, re.S)
HAJ = textwrap.dedent(once(r"\n  HEAD_APPROVAL_JQ: \|\n((?:    [^\n]*\n|\n)+)", SRC, "HEAD_APPROVAL_JQ"))
check(len(SAID) == 3 and all("approved=true" in x for x in SAID) and guard.count("approved=true") == 3, "I5 each skip=reviewed end of the guard can say approved", SAID)
for what, mine, want in (("a standing approval", [{"state": "APPROVED", "body": ""}], True), ("a dismissed approval, so none", [], False)):
    with tempfile.TemporaryDirectory() as d:
        rc, out = bash("set -euo pipefail\n" + "".join(x for x in SAID if "HEAD_APPROVAL_JQ" in x) + "\ncat \"$GITHUB_OUTPUT\"\n",
                       {"GITHUB_OUTPUT": d + "/out", "HEAD_APPROVAL_JQ": HAJ, "mine": json.dumps(mine)}, d)
    check(rc == 0 and "skip=reviewed\n" in out and ("approved=true\n" in out) == want, f"I6 one round per head, {what}: approved is {'said' if want else 'not said'}", f"({rc} {out!r})")

# ---- J ---- LOCAL: a long title and description is cut, not refused --------
CUT = 32768
CUT_CL = once(r"\n(jq -r '\"Title: [^\n]*\n(?:[^\n]*\n)*?rm -f [^\n]*\n)", FETCH, "the lines that write pr.md")
PREP = step_run(SRC, "Prepare the reviewer's config, the change and the prompt")
CUT_OC = once(r"\n(mark=\$\(od [^\n]*\n.*?\n\} > \"\$OC_DATA/prompt\.md\"\n.*)", PREP, "the lines that write the opencode prompt")


def described(script, body, jq_fails=False):
    """script with the pull request's body -> exit status, output, {file: bytes} of the work directory."""
    with tempfile.TemporaryDirectory() as d:
        w = pathlib.Path(d, "w")
        (w / "data").mkdir(parents=True)
        pathlib.Path(d, "pr.json").write_text(json.dumps({"title": "T", "body": body}))
        pathlib.Path(d, "rules").write_text("THE RULES\n")
        if jq_fails:
            pathlib.Path(d, "jq").write_text("#!/bin/sh\ncat >/dev/null\necho 'Title: T'\nexit 5\n")
            pathlib.Path(d, "jq").chmod(0o755)
        env = {"CW": str(w), "WORK": str(w), "OC_DATA": str(w / "data"), "REVIEW_PROMPT": f"{d}/rules", "PR_JSON": f"{d}/pr.json", "EVENT_SHA": H, "PR_NUM": "7",
               "GITHUB_REPOSITORY": "o/r", "GITHUB_REPOSITORY_OWNER": "o", "REPO": "r", "DRAFT": "false", "base": "b" * 40, "base_ref": "main", "nonce": "n", "what": "x"}
        rc, out = bash('set -euo pipefail\nshopt -s inherit_errexit\npr=$(cat "$PR_JSON")\n' + script, env, d)
        return rc, out[-300:], {str(p.relative_to(w)): p.read_bytes() for p in w.rglob("*") if p.is_file()}


def fenced(prompt):
    m = re.search(rb"\nBEGIN-PR-([0-9a-f]+)\n(.*)\nEND-PR-\1\n", prompt, re.S)
    return m.group(2) if m else None


for who, script, name, read in (("claude", CUT_CL, "data/pr.md", lambda b: b), ("opencode", CUT_OC, "data/prompt.md", fenced)):
    for what, body in (("of 200000 bytes", "x" * 200000), ("that is short", "one\n\ntwo")):
        rc, out, tree = described(script, body)
        whole = f"Title: T\n\n{body}\n".encode()
        got = read(tree.get(name, b""))
        check(rc == 0 and got == whole[:CUT], f"J1 {who}: a description {what}: exit 0, {'its first 32768 bytes' if len(whole) > CUT else 'whole'}",
              f"({rc} {len(got or b'')} {out!r})")
        check(set(tree) == {name}, f"J2 {who}: ... and no other file is left", sorted(tree))
    rc, out, tree = described(script, "x", jq_fails=True)
    check(rc != 0, f"J3 {who}: a jq that fails fails the step", f"({rc} {out!r})")

# ---- K ---- LOCAL: needs-owner taken off starts a round -------------------
ROUND = {"codex": once(r"\n(case \"\$\{EVENT_ACTION\}:\$\{EVENT_LABEL\}\" in\n *ready_for_review:.*?\nesac\n)", guard, "the guard's round-start case"),
         "Claude": once(r"\n(case \"\$EVENT_ACTION:\$EVENT_LABEL\" in\n.*?\nesac\n)", nrun, "the routing job's round-start case")}
for route, case in ROUND.items():
    for act, lb, starts in (("unlabeled", "needs-owner", True), ("labeled", "code-review", True), ("synchronize", "", True),
                            ("unlabeled", "code-review", False), ("unlabeled", "task:ready", False), ("labeled", "needs-owner", False)):
        with tempfile.TemporaryDirectory() as d:
            rc, out = bash('set -euo pipefail\nfail() { echo "FAIL: $*"; exit 3; }\n' + case + "echo ROUND-STARTS\n",
                           {"EVENT_ACTION": act, "EVENT_LABEL": lb, "REVIEWER": "r", "EVENT_SHA": H, "GITHUB_OUTPUT": f"{d}/out"}, d)
            skip = pathlib.Path(d, "out").read_text() if pathlib.Path(d, "out").exists() else ""
        ok = (rc == 0 and out == "ROUND-STARTS\n" and skip == "") if starts else (
            "ROUND-STARTS" not in out and "needs-owner" in out and (rc, skip) == ((0, "skip=not-ready\n") if route == "codex" else (3, "")))
        check(ok, f"K1 the {route} route: {act} {lb or '(no label)'} starts {'a' if starts else 'no'} round", f"({rc} {skip!r} {out[-300:]!r})")
check(ran("unlabeled", "needs-owner") == {"review": REQUIRED}, "K2 needs-owner taken off runs the codex job", ran("unlabeled", "needs-owner"))
nif = expr("norunner", "if")
check("route == 'claude'" in nif and "github.event.action" not in nif, "K3 the routing job runs on every event of the Claude route", nif)

# ---- L ---- LOCAL: both no-code approvals wait for CI Gate -----------------
NOCODE = once(r"\nowner_hold \"\$\(jq -c [^\n]*\n(.*?)\nlabels=\$\(jq -c ", guard, "the guard's no-code approvals")
TRUSTED = once(r"\n  TRUSTED_PR: '([^\n]*)'\n", SRC, "TRUSTED_PR")
BOT = once(r"\n  DEPENDENCY_BOT: '([^\n]*)'\n", SRC, "DEPENDENCY_BOT")


def nocode(kind, status, conclusion, code=200, gate="", forge="github"):
    """The guard's lines for a no-code head: (rc, its outputs, the calls, the header file is left, the log)."""
    runs = [{"id": 1, "name": "CI Gate", "status": status, "conclusion": conclusion, "app": {"slug": "github-actions"}}] if status else []
    pr = {"user": {"login": BOT if kind == "deps" else "dev"}, "head": {"repo": {"full_name": "o/r"}}, "base": {"repo": {"full_name": "o/r"}}}
    with tempfile.TemporaryDirectory() as d:
        stub = curl_stub(d, [["GET", rf"/commits/{H}/check-runs\?check_name=CI%20Gate&", code, {"check_runs": runs}]])
        rc, out = bash("set -euo pipefail\nshopt -s inherit_errexit\numask 077\n" + 'die() { echo "::error::$*"; exit 1; }\n' + cgs + fn(guard, "designed_exit")
                       + NOCODE + "\necho PAST-THE-APPROVALS\n",
                       {"FORGE": forge, "WORK": d, "EVENT_SHA": H, "GITHUB_OUTPUT": f"{d}/out", "REPO_API": "https://api.github.com/repos/o/r",
                        "ACTIONS_TOKEN": "tok-l", "STUB_DIR": d, "REVIEW_GATE": gate, "TRUSTED_PR": TRUSTED, "TRUSTED_AUTHORS": "^dev$",
                        "DEPENDENCY_BOT": BOT, "CODE": "true" if kind == "deps" else "false", "DEPS": "true" if kind == "deps" else "",
                        "pr": json.dumps(pr)}, stub)
        o = pathlib.Path(d, "out")
        return rc, o.read_text() if o.exists() else "", calls(d), pathlib.Path(d, "gha.hdr").exists(), out


APPROVED = {"deps": "requested=true\nnocode=true\ndeps=true\n", "trusted": "requested=true\nnocode=true\n"}
for kind, name in (("deps", "a dependency update"), ("trusted", "a trusted no-code head")):
    for what, st, con in (("pending", "in_progress", None), ("failed", "completed", "failure"), ("missing", None, None)):
        for gate, want_rc, again in (("", 1, FAILED), ("status", 0, WHOLE)):
            rc, outs, cs, left, out = nocode(kind, st, con, gate=gate)
            check(rc == want_rc and outs == "requested=true\nskip=ci-pending\n" and "[ci-gate]" in out and len(cs) == 1 and not left,
                  f"L1 {name}, CI Gate {what}, REVIEW_GATE={gate or 'unset'}: no approval, skip=ci-pending", f"({rc} {outs!r} {len(cs)} {left} {out[-300:]!r})")
            ann = [l.split("::", 2)[2] for l in out.splitlines() if l.startswith(("::error::", "::notice::"))]
            end = "success" if rc == 0 else "failure"
            _, got, log = on_ci([jb(83, end, (GUARD, end), (GATE, "skipped"))], {83: ann})
            check(got == [again], f"L2 ... on-ci starts it again when CI is green ({what}, REVIEW_GATE={gate or 'unset'})", f"({got} {ann} {log[-300:]!r})")
    rc, outs, cs, left, out = nocode(kind, "completed", "success")
    check(rc == 0 and outs == APPROVED[kind] and len(cs) == 1 and cs[0]["hdr"] == "Authorization: Bearer tok-l\n" and cs[0]["mode"] == "0o600" and not left,
          f"L3 {name}, CI Gate green: approved, its outputs as before", f"({rc} {outs!r} {len(cs)} {left} {out[-300:]!r})")
    rc, outs, cs, left, out = nocode(kind, "completed", "success", code=500)
    check(rc == 1 and outs == "" and f"cannot read CI Gate on {H}" in out, f"L4 {name}, CI Gate cannot be read: the step stops", f"({rc} {outs!r} {out[-300:]!r})")
rc, outs, cs, left, out = nocode("trusted", None, None, forge="gitea")
check(rc == 0 and outs == APPROVED["trusted"] and cs == [], "L5 Gitea: a trusted no-code head reads no CI Gate, as before", f"({rc} {outs!r} {len(cs)} {out[-300:]!r})")

# ---- Q ---- LOCAL: the merge queue passes what the gate passes without a review ----
QUEUE, GATE_RUN = step_run(job(SRC, "queue"), "Require an allowlisted approval of the queued PR's head"), step_run(job(SRC, "gate"), "Require a Codex approval of the head, or a no-review change")
RULES = r"\n(n=\$\(jq 'length' <<<\"\$files\"\)\n.*?\n  if printf '%s\\n%s\\n%s\\n' \"\$pr\" \"\$files\" \"\$commits\" \|\n.*?\nfi\n)"
CI_READ = r"\n(  if \[ -z \"\$config\" \] && \[ \"\$FORGE\" = github \]; then\n.*?\n  fi\n)"
check(once(RULES, QUEUE, "the queue's no-review rules") == once(RULES, GATE_RUN, "the gate's no-review rules"), "Q0 the queue's no-review rules are the gate's lines")
check(once(CI_READ, QUEUE, "the queue's CI Gate read") == once(CI_READ, GATE_RUN, "the gate's CI Gate read"), "Q0 ... and so is its CI Gate read")
check("\n      checks: read" in job(SRC, "queue"), "Q0 ... and its token reads checks")
TOP = once(r"\nenv:\n(.*?)\njobs:\n", SRC, "the workflow env") + "\n"
ENV = {k: v.replace("''", "'") for k, v in re.findall(r"^  ([A-Z][A-Z0-9_]*): '([^\n]*)'$", TOP, re.M)}
ENV |= {k: textwrap.dedent(v) for k, v in re.findall(r"^  ([A-Z][A-Z0-9_]*): \|\n((?:    [^\n]*\n|\n)+)", TOP, re.M)}
QB, QC = "b" * 40, "c" * 40
MD = {"filename": "docs/guide.md", "status": "modified", "patch": "@@ -1 +1 @@\n-a\n+b"}
GO = {"filename": "pkg/a.go", "status": "modified", "patch": "@@ -1 +1 @@\n-a\n+b"}
MOD = {"filename": "go.mod", "status": "modified", "patch": "@@ -1 +1 @@\n-\tgolang.org/x/net v0.1.0\n+\tgolang.org/x/net v0.2.0"}
WFL = {"filename": ".github/workflows/release.yml", "status": "modified", "patch": "@@ -1 +1 @@\n-a\n+b"}


def queued(files, ci=("completed", "success"), author="dev", reviews=(), count=None, labels=(), verified=True, then=None, code=200, fork=False):
    """The queue step's own lines on a queued pull request: (rc, the log)."""
    bot = author == BOT
    who = {"login": author, "id": 49699333 if bot else 5, "type": "Bot" if bot else "User"}
    pr = {"number": 7, "state": "open", "draft": False, "user": who, "labels": [{"name": x} for x in labels], "changed_files": len(files) if count is None else count,
          "commits": 1, "head": {"sha": H, "repo": {"full_name": "f/r" if fork else "o/r"}}, "base": {"sha": QB, "ref": "main", "repo": {"full_name": "o/r"}}}
    commit = {"author": who, "committer": {"login": "web-flow", "id": 19864447},
              "commit": {"committer": {"email": "noreply@github.com"}, "verification": {"verified": verified, "reason": "valid" if verified else "unsigned"}}}
    runs = [{"id": 1, "name": "CI Gate", "status": ci[0], "conclusion": ci[1], "app": {"slug": "github-actions"}}] if ci else []
    tree = {"truncated": False, "tree": [{"path": f["filename"], "mode": "100644", "type": "blob", "sha": "d" * 40} for f in files]}
    with tempfile.TemporaryDirectory() as d:
        stub = curl_stub(d, [["GET", rf"/commits/{H}/check-runs\?check_name=CI%20Gate&", code, {"check_runs": runs}],
                             ["GET", r"/pulls/7/files\?.*page=1$", 200, files], ["GET", r"/pulls/7/reviews\?.*page=1$", 200, list(reviews)],
                             ["GET", r"/pulls/7/commits\?.*page=1$", 200, [commit]], ["GET", r"/(pulls/7/(files|reviews|commits)|issues/7/timeline)\?", 200, []],
                             ["GET", r"/git/trees/", 200, tree], ["GET", r"/pulls/7$", 200, pr], ["GET", r"/actions/runs/9$", 200, {"workflow_id": 3}],
                             ["GET", r"/actions/workflows/3/runs\?", 200, {"total_count": 0, "workflow_runs": []}]])
        if then:  # the live pull request, once CI Gate was read
            c = pathlib.Path(stub, "curl")
            c.write_text(c.read_text().replace('st, body = 404, "{}"', 'st, body = 404, "{}"\nif "check_name=CI" in url: open(f"{d}/read", "w").close()')
                         .replace("if out: open(out", f"if url.endswith('/pulls/7') and os.path.exists(f'{{d}}/read'): body = json.dumps({{**json.loads(body), **json.loads({json.dumps(json.dumps(then))})}})\nif out: open(out", 1))
        p = subprocess.run(["bash", "-c", QUEUE], capture_output=True, text=True, timeout=120, check=False, cwd=d, env={
            **ENV, "PATH": f"{stub}:{os.environ['PATH']}", "HOME": d, "STUB_DIR": d, "FORGE": "github", "REPO_API": "https://api.github.com/repos/o/r", "GH_API_TOKEN": "t",
            "GITHUB_REPOSITORY": "o/r", "GITHUB_RUN_ID": "9", "REVIEWER": "rev[bot]", "REVIEW_APPROVERS": "rev[bot],lead", "TENANT_APPROVER_ID": "77", "TRUSTED_AUTHORS": "^dev$",
            "CR_DEFAULT_BRANCH": "main", "QUEUE_REF": f"refs/heads/gh-readonly-queue/main/pr-7-{QB}", "QUEUE_BASE": "refs/heads/main", "QUEUE_SHA": QC})
        return p.returncode, p.stdout + p.stderr


def said(who, state, body="x"):
    return {"id": 1, "user": {"login": who, "id": 8, "type": "User"}, "state": state, "commit_id": H, "body": body, "submitted_at": "2026-01-01T00:00:00Z"}


for what, want, msg, args in (
        ("documents only, CI Gate green", 0, "are not code and CI Gate is green", {}),
        ("... CI Gate pending", 3, "[ci-gate]", {"ci": ("in_progress", None)}),
        ("... CI Gate failed", 3, "[ci-gate]", {"ci": ("completed", "failure")}),
        ("... CI Gate missing", 3, "[ci-gate]", {"ci": None}),
        ("... CI Gate cannot be read", 3, "HTTP 500", {"code": 500}),
        ("... a standing change request", 3, "requested changes on", {"reviews": [said("lead", "CHANGES_REQUESTED")]}),
        ("... an untrusted author", 3, "no rev[bot] approval", {"author": "someone"}),
        ("... a fork", 3, "no rev[bot] approval", {"fork": True}),
        ("... needs-owner", 3, "on hold", {"labels": ["needs-owner"]}),
        ("... the files not read in full", 3, "not read in full", {"count": 2, "reviews": [said("lead", "APPROVED")]}),
        ("... the files not read in full, no approval", 3, "no rev[bot] approval", {"count": 2}),
        ("... the head moved during the reads", 3, "was closed, moved", {"then": {"head": {"sha": QC}}}),
        ("... needs-owner put on during the reads", 3, "was closed, moved", {"then": {"labels": [{"name": "needs-owner"}]}}),
        ("one code file, no approval", 3, "no rev[bot] approval", {"files": [MD, GO]}),
        ("one code file, an allowlisted approval", 0, "lead approved", {"files": [MD, GO], "reviews": [said("lead", "APPROVED")]}),
        ("a release workflow, no approval", 3, "no rev[bot] approval", {"files": [MD, WFL]}),
        ("a dependency update, CI Gate green", 0, "is a dependency update by", {"files": [MOD], "author": BOT}),
        ("... CI Gate failed", 3, "[ci-gate]", {"files": [MOD], "author": BOT, "ci": ("completed", "failure")}),
        ("... a commit that is not verified", 3, "no rev[bot] approval", {"files": [MOD], "author": BOT, "verified": False}),
        ("... with a code file", 3, "no rev[bot] approval", {"files": [MOD, GO], "author": BOT})):
    rc, out = queued(**{"files": [MD], **args})
    check(rc == want and msg in out, f"Q1 the queue: {what}: {'passes' if want == 0 else 'fails'}", f"({rc} {out[-500:]!r})")

# ---- W -------------------------------------------------------------------
ver = lambda name, src: tuple(int(x) for x in once(r"^# " + name + r"-template: v(\d+)\.(\d+)\.(\d+) ", src, f"{name}'s version"))
check(ver("code-review", SRC) >= (5, 22, 1) and ver("code-review-on-ci", OC) >= (1, 1, 4) and ver("code-review-claude", CL) >= (1, 3, 8),
      "W1 the versions are v5.22.1, v1.1.4 and v1.3.8 or later")
suites = once(r"\n      local suites='([^']*)'\n", SRC, "cr_split's template suites")
p = subprocess.run(["jq", "-n", "--arg", "re", suites, '"testdata/code-review-v5221-tests.py" | test($re)'], capture_output=True, text=True, check=False)
check(p.stdout.strip() == "true", "W3 this suite is a template suite, so not code")
# The README and Docs Gate are the handbook's; a repository's copy has neither.
# LOCAL: W2 is under this condition too: this repository does not carry CHANGELOG-code-review.md.
if HERE.parent.name == "github-actions" and HERE.parents[1].name == "templates":
    check("\n# v5.22.1 " in (WORKFLOW.parent / "CHANGELOG-code-review.md").read_text(), "W2 the changelog has the v5.22.1 entry")
    rows = {m.group(1): m.group(0) for m in re.finditer(r"^\| `([^`]+)` \|[^\n]*$", (HERE.parent / "README.md").read_text(), re.M)}
    check(all("testdata/code-review-v5221-tests.py" in rows.get(f, "") for f in ("code-review.yml", "code-review-on-ci.yml", "code-review-claude.yml")),
          "W4 the README rows name this suite")
    check("**Requires a `ci.yml` whose `run-name` is `CI: PR #<number> into ...`" in rows.get("pr-closed.yml", ""),
          "W5 the pr-closed.yml row states the run-name it needs")
    check("testdata/code-review-v5221-tests.py" in (HERE.parents[3] / ".github/workflows/docs-ci.yml").read_text(), "W6 Docs Gate runs this suite")

print()
if FAILS:
    print(f"FAILED: code-review v5.22.1 tests, {len(FAILS)} failures")
    sys.exit(1)
print("All code-review v5.22.1 tests pass.")

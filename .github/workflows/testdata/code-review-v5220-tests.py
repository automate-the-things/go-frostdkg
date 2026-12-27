"""code-review-v5220-tests.py -- the regression tests for code-review.yml
v5.22.0 and code-review-claude.yml v1.3.7: a second round is scoped (owner
ruling 2105).

REVIEW_SCOPE_JQ, the guard's scope lines, the review step's scope decision,
prompt and scope filter, and the post step's verdict and review body are read
out of the workflow and run under bash, jq and git (a throwaway repository).
No codex runs: its answer is a findings file. The Claude workflow's scope
lines and its `Read the change` step run against a curl stub. Nothing reaches
the network.

  A. The scope: the reviewer's latest verdict on another head, when it lists
     a finding of P0 to P2. None, a verdict on this head only, another
     account's, an approval with no such finding or a verdict that left files
     unread: a full round. LOCAL: so is a change request whose blocking
     findings cannot all be read; free text before the findings ends nothing.
  B. The review step: the earlier head an ancestor -> a scoped prompt (the
     findings numbered and verbatim, the fix diff), the fix diff's files; a
     head that is missing or no ancestor -> a full round and a notice; no
     scope -> the prompt of v5.21.2. LOCAL: the not-code names are left out,
     but a rename to or from a code path keeps both its names. So they are when
     the head changes only code; with no split result every name stays.
  C. The scope filter and the verdict: an earlier finding fixed, not fixed,
     regressed, not answered; a finding in the fix diff; a finding outside it
     is follow-up and never changes the verdict; the incomplete rule holds.
  M. The marker carries scoped=<the earlier head> after round=; a full round's
     marker and body are as before.
  N. The next round reads a scoped verdict: its open findings, never the
     follow-up section or the earlier-findings list; nor does the factory's
     count of blocking findings (verdicts.py) take them.
  K. The Claude route: the wait's scope (an ancestor by the compare API, else
     full with a notice), the fix diff as change.diff, the scoped prompt.
  S. cr_split: this suite is a template suite.
  W. Wiring: the versions, the changelog, the README rows, Docs Gate.

Run: python3 -I code-review-v5220-tests.py [workflow]
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
WORKFLOW = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "code-review.yml"
CLAUDE = WORKFLOW.parent / "code-review-claude.yml"
FAILS = []
V = r"v5\.(2[2-9]|[3-9][0-9])\.[0-9]+"
CV = r"v1\.(3\.([7-9]|[1-9][0-9])|([4-9]|[1-9][0-9])\.[0-9]+)"
U = "reviewer-app[bot]"
B40 = "b" * 40
H1, H2, GONE = "1" * 40, "2" * 40, "9" * 40


def fatal(msg):
    print(f"FATAL: {msg}")
    sys.exit(9)


def check(ok, what):
    print(("ok   " + what.split("\n", 1)[0]) if ok else ("FAIL " + what))
    if not ok:
        FAILS.append(what)


def once(pattern, text, what):
    found = re.findall(pattern, text, re.S)
    if len(found) != 1:
        fatal(f"{what}: found {len(found)} times, want 1")
    return found[0]


def job(src, name):
    return once(r"\n  " + re.escape(name) + r":\n(.*?)(?=\n  [a-z][a-z0-9-]*:\n|\Z)", src, f"the job '{name}'")


def step(text, name):
    return once(r"\n      - name: " + re.escape(name) + r"\n(.*?)(?=\n      - (?:name|uses): |\n      # |\Z)", text, f"the step '{name}'")


def dedent(block, n=10):
    return "\n".join(l[n:] if l.startswith(" " * n) else l.strip() for l in block.split("\n"))


def bash(script, args=(), env=None, cwd=None, path_dir=None):
    e = dict(os.environ)
    if path_dir:
        e["PATH"] = f"{path_dir}:{e['PATH']}"
    e.update(env or {})
    p = subprocess.run(["bash", "-c", script, "bash", *map(str, args)], capture_output=True, text=True, env=e, cwd=cwd, timeout=120)
    return p.returncode, p.stdout + p.stderr


def git(repo, *a):
    p = subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *a],
                       capture_output=True, text=True)
    if p.returncode:
        fatal(f"git {' '.join(a)}: {p.stderr}")
    return p.stdout.strip()


def item(priority, title, where="a.go:1", body="the body"):
    return f"- **{priority}** {title} (`{where}`)\n\n  {body}\n"


def codex_body(head, rnd, items, extra="", unread=False):
    return (f"<!-- codex-review:verdict head={head} patch={'a' * 40} ctx={'b' * 40} round={rnd}{extra} -->\n## Codex review: X\n\n"
            f"Head `{head}`, model `m`, effort `high`, round {rnd}, [run](u).\n\nThe summary.\n\n"
            + ("No findings.\n" if not items else "### Findings\n\n" + "\n".join(items))
            + ("\n### Not read in full\n\nThe next round reads these changed files: `z.go`.\n" if unread else "")
            + "\nP0 and P1 request changes; P2 and P3 are advisory.\n")


def review(rid, state, body, user=U, commit=None):
    return {"id": rid, "user": {"login": user}, "state": state, "body": body, "commit_id": commit or H1, "submitted_at": f"2026-01-01T00:00:{rid:02d}Z"}


def finding(priority, title="t", file="a.go", line=1, body="b"):
    return {"priority": priority, "title": title, "body": body, "file": file, "line": line}


def doc(summary, findings=(), unread=()):
    return {"summary": summary, "findings": list(findings), "unread": list(unread)}


# The factory's count of a review's blocking findings: a copy of FINDING_START
# and _plain from the factory's verdict parser (its findings() and blocking()),
# which reads a verdict to count what blocks. Kept in step by hand.
FINDING_START = re.compile(r"^(P[0-3])(?:\s+Badge)?(?![A-Za-z0-9/,])(?!\s+(?:and|or|to|through)\b)[\s:.)\]\u2013\u2014-]*(.*)$")


def factory_blocking(body):
    def plain(line):
        line = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", line)
        line = re.sub(r"<[^>]+>", "", line)
        line = line.replace("**", "").replace("__", "")
        line = re.sub(r"\[(P[0-3])\]", r"\1", line)
        return re.sub(r"^[\s>#*+-]*(?:\d+[.)]\s*)?[\s*+-]*", "", line).strip()
    found = [m.group(1) for m in (FINDING_START.match(plain(l)) for l in body.splitlines()) if m]
    return [x for x in found if x in ("P0", "P1")]


CURL = r'''#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
out, url, i = None, "", 0
while i < len(a):
    if a[i] == "-o": out = a[i + 1]; i += 1
    elif a[i].startswith("http"): url = a[i]
    i += 1
open(os.environ["STUB_DIR"] + "/calls", "a").write(url + "\n")
st, body = 404, "{}"
for sub, s, b in json.load(open(os.environ["STUB_DIR"] + "/routes.json")):
    if sub in url:
        st, body = s, (b if isinstance(b, str) else json.dumps(b)); break
if out: open(out, "w").write(body)
else: sys.stdout.write(body)
if "-w" in a: sys.stdout.write(str(st))
'''


def main():
    src = WORKFLOW.read_text()
    rev = job(src, "review")
    lib = dedent(once(r"cat > \"\$WORK/lib\.sh\" <<'LIB'\n(.*?)\n          LIB\n", rev, "lib.sh"))
    fok = once(r"\n(findings_ok\(\) \{\n.*?\n\})\n", lib, "findings_ok")
    scope_jq = dedent(once(r"\n  REVIEW_SCOPE_JQ: \|\n(.*?)\n  # ", src, "REVIEW_SCOPE_JQ"), 4)
    guard = step(rev, "Check the container, the request, the head and any standing verdict")
    g_scope = dedent(once(r"\n(          scope=\$\(jq -c --arg u \"\$REVIEWER\"[^\n]*\n          \[ \"\$scope\" = null \][^\n]*\n)", guard, "the guard's scope lines"))
    codex = step(rev, "Review the head with codex as uid 1000")
    r_scope = dedent(once(r"\n(          scoped=''\n          if \[ -s \"\$WORK/scope\.json\" \]; then\n.*?\} > \"\$WORK/prompt\.md\"\n)", codex,
                          "the review step's scope decision and prompt"))
    # LOCAL: the review step's file list of a full round, and the helper that builds every list.
    r_files = dedent(once(r"\n(          base=\$\(as_codex git merge-base .*?; nothing to review\"\n)", codex, "the review step's file list"))
    r_names = "".join(re.findall(r"(?:^|\n)(diff_names\(\) \{[^\n]*\n.*?\n\}\n)", r_files, re.S))
    # LOCAL: the not-code rules of the workflow env, which the step evals for a name the head's list does not have.
    notcode_env = {"NOT_CODE_SH": dedent(once(r"\n  NOT_CODE_SH: \|\n((?:    [^\n]*\n|\n)+)", src, "NOT_CODE_SH"), 4),
                   "NON_CODE_PATHS": once(r"\n  NON_CODE_PATHS: '([^\n]*)'\n", src, "NON_CODE_PATHS")}
    r_apply = dedent(once(r"\n(          if \[ -n \"\$scoped\" \]; then\n            jq --slurpfile sc .*?\n          fi\n)", codex, "the scope filter"))
    post = step(rev, "Post the verdict")
    p_body = dedent(once(r"\n(            findings_ok \"\$WORK/findings\.json\" \|\|\n.*?mv \"\$WORK/body\.scoped\" \"\$WORK/body\.md\"\n            fi\n)", post,
                         "the verdict and the review body"), 12)

    def scope(reviews, head=H2):
        p = subprocess.run(["jq", "-c", "--arg", "u", U, "--arg", "s", head, scope_jq], input=json.dumps(reviews), capture_output=True, text=True)
        if p.returncode:
            fatal(f"REVIEW_SCOPE_JQ failed: {p.stderr}")
        return json.loads(p.stdout)

    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)

        # ---- A: the scope ------------------------------------------------------
        one = item("P1", "a blocker", "a.go:7", "line one\n  line two")
        two = item("P2", "a nit", "b.go:3")
        rc1 = review(1, "CHANGES_REQUESTED", codex_body(H1, 1, [one, two], extra=f" base={B40} base_ref=main"))
        s = scope([rc1])
        check(s is not None and s["head"] == H1 and s["round"] == 1 and s["findings"] == [one.rstrip(), two.rstrip()],
              f"A1 an earlier verdict with findings on another head: scoped, its findings verbatim ({s})")
        check(scope([]) is None, "A2 no earlier verdict: a full round")
        check(scope([review(1, "CHANGES_REQUESTED", codex_body(H2, 1, [one]), commit=H2)]) is None, "A3 a verdict on this head only: a full round")
        check(scope([review(1, "CHANGES_REQUESTED", codex_body(H1, 1, [one]), user="someone")]) is None, "A4 another account's verdict: a full round")
        check(scope([rc1, review(2, "APPROVED", codex_body("3" * 40, 2, []))]) is None,
              "A5 the latest earlier verdict is an approval with no findings: a full round, whatever an older one listed")
        check(scope([review(1, "APPROVED", codex_body(H1, 1, [item("P3", "style")]))]) is None, "A6 ... or with a P3 only")
        s = scope([review(1, "APPROVED", codex_body(H1, 1, [two]))])
        check(s is not None and s["findings"] == [two.rstrip()], f"A7 an approval that lists a P2: scoped ({s})")
        check(scope([review(1, "CHANGES_REQUESTED", codex_body(H1, 1, [one], unread=True))]) is None,
              "A8 a verdict that left changed files unread: a full round, so they are read")
        s = scope([review(1, "DISMISSED", codex_body(H1, 1, [one]))])
        check(s is not None and len(s["findings"]) == 1, "A9 a dismissed verdict still scopes the next round")
        cl = (f"<!-- codex-review:verdict head={H1} round=3 -->\n<!-- claude-review:verdict head={H1} model=claude-x -->\n## Claude review\n\n"
              "Some prose. P1 is mentioned here.\n\n### P1: the token is logged\n\nauth.go:12 writes it.\n\nMore.\n\n**P2** naming (x.go:1)\n\ntext\n\n"
              "### Notes\n\nnothing\n\nVERDICT: REQUEST_CHANGES\n")
        s = scope([review(1, "CHANGES_REQUESTED", cl)])
        check(s is not None and s["round"] == 3 and s["findings"] == ["### P1: the token is logged\n\nauth.go:12 writes it.\n\nMore.", "**P2** naming (x.go:1)\n\ntext"],
              f"A10 a Claude verdict of the same account (headings, no list): scoped, prose and the verdict line left out ({s})")
        check(scope([review(1, "COMMENTED", codex_body(H1, 1, [one]))]) is None, "A11 a comment is no verdict")

        # LOCAL: ---- A14 to A27: every blocking finding of a change request is accounted for, else a full round ----
        FU = "## Follow-up (not blocking)"
        def codex_said(summary, items, **kw):
            return codex_body(H1, 1, items, **kw).replace("The summary.", summary)
        def claude_said(text, state="CHANGES_REQUESTED"):
            return scope([review(1, state, f"<!-- codex-review:verdict head={H1} round=3 -->\n<!-- claude-review:verdict head={H1} model=claude-x -->\n{text}\n")])
        def found(s):
            return None if s is None else s["findings"]
        s = found(scope([review(1, "CHANGES_REQUESTED", codex_said(f"Read it.\n\n{FU}\n\nNothing.", [one, two]))]))
        check(s == [one.rstrip(), two.rstrip()], f"A14 the follow-up heading in a Codex summary does not end the reading ({s})")
        s = found(claude_said(f"Summary.\n\n{FU}\n\nNothing.\n\n### Findings\n\n{one}\n{two}\n{FU}\n\n- **P0** elsewhere (z.go:1)"))
        check(s == [one.rstrip(), two.rstrip()], f"A15 ... nor in a Claude summary; the section after the findings stays out ({s})")
        check(claude_said(f"Summary.\n\n{two}\n{FU}\n\n{one}") is None, "A16 a finding after the follow-up heading of a body with no findings heading: a full round")
        s = found(claude_said("### Findings\n\n### 1. P1: the token is logged\n\nauth.go:12\n\n- **P2** naming (x.go:1)"))
        check(s == ["### 1. P1: the token is logged\n\nauth.go:12", "- **P2** naming (x.go:1)"], f"A17 a numbered P1 heading beside a P2 list item: both are findings ({s})")
        for n, form in enumerate(("### 1) **P1** t", "1. **[P1] t**", "- 1. P1 t", "**1. P1** t", "### [P1] t")):
            s = found(claude_said(f"### Findings\n\n{form}\n\n{two}"))
            check(s == [form, two.rstrip()], f"A18.{n} the form '{form}' is a finding ({s})")
        check(scope([review(1, "CHANGES_REQUESTED", codex_body(H1, 1, [two]))]) is None, "A19 a Codex change request that lists only a P2, while P0 and P1 block: a full round")
        body = codex_body(H1, 1, [two]).replace("P0 and P1 request changes; P2 and P3 are advisory.", "P0, P1 and P2 request changes; P3 is advisory.")
        check(found(scope([review(1, "CHANGES_REQUESTED", body)])) == [two.rstrip()], "A20 ... and scoped when the review says that P2 blocks")
        check(claude_said(f"I could not finish.\n\n{two}") is None, "A21 a Claude change request with no readable blocking finding: a full round")
        for n, form in enumerate(("### The token is logged (P1)", "Severity: P1", "| P1 | auth.go | the token is logged |", "P1: the token is logged", "### Blocking: P0 in auth.go")):
            check(claude_said(f"### Findings\n\n{one}\n{form}\n\ntext") is None, f"A22.{n} a blocking finding in the form '{form}' beside a readable one: a full round")
        check(claude_said("### Findings\n\n**P2** naming\n\n> P1: the token is logged\n\n**P1** a blocker") is None, "A23 ... or inside the text of another finding")
        check(claude_said(f"### P1: the token is logged\n\n### Findings\n\n{one}") is None, "A24 ... or before the findings heading")
        check(scope([review(1, "CHANGES_REQUESTED", codex_said("Read it.\n\n### Findings\n\nNone here.", [one]))]) is None, "A25 two findings headings in a Codex body: a full round")
        s = found(claude_said("### P1: the token is logged\n\n**Severity:** P1\n\nP0 and P1 request changes; P2 and P3 are advisory."))
        check(s is not None and len(s) == 1, f"A26 a finding that states its own priority again, and the rule line: scoped ({s})")
        s = found(scope([review(1, "DISMISSED", codex_body(H1, 1, [two]).replace("Codex review: X", "Codex review: Approve"))]))
        check(s == [two.rstrip()], f"A27 a dismissed approval that lists a P2: scoped, as before ({s})")

        # the guard's lines
        def guard_run(reviews):
            work = root / "gwork"
            subprocess.run(["rm", "-rf", str(work)], check=True)
            work.mkdir()
            h = f"set -euo pipefail\nWORK=$1; all=$(cat \"$2\"); round=2\ndie() {{ echo \"DIE: $*\"; exit 7; }}\n{g_scope}"
            (root / "all.json").write_text(json.dumps(reviews))
            rc, o = bash(h, [work, root / "all.json"], {"REVIEWER": U, "EVENT_SHA": H2, "PR_NUM": "7", "REVIEW_SCOPE_JQ": scope_jq})
            f = work / "scope.json"
            return rc, o, json.loads(f.read_text()) if f.exists() else None
        rc, o, sc = guard_run([rc1])
        check(rc == 0 and sc is not None and sc["head"] == H1 and len(sc["findings"]) == 2, f"A12 the guard writes the scope for the review step ({rc} {o})")
        rc, o, sc = guard_run([])
        check(rc == 0 and sc is None, f"A13 ... and nothing on a first round ({rc} {o})")

        # ---- B: the review step ------------------------------------------------
        repo = root / "src"
        repo.mkdir()
        git(repo, "init", "-q", "-b", "main")
        (repo / "a.go").write_text("package a\n")
        git(repo, "add", "."), git(repo, "commit", "-qm", "base")
        base = git(repo, "rev-parse", "HEAD")
        for n in ("a.go", "b.go", "c.go"):
            (repo / n).write_text(f"package a // {n} round one\n")
        (repo / "NOTES.md").write_text("one\n")
        git(repo, "add", "."), git(repo, "commit", "-qm", "round one")
        prev = git(repo, "rev-parse", "HEAD")
        (repo / "a.go").write_text("package a // fixed\n")
        (repo / "NOTES.md").write_text("two\n")
        git(repo, "add", "."), git(repo, "commit", "-qm", "fix")
        head = git(repo, "rev-parse", "HEAD")
        git(repo, "checkout", "-q", "--orphan", "other"), git(repo, "commit", "-qm", "elsewhere")
        aside = git(repo, "rev-parse", "HEAD")
        git(repo, "checkout", "-q", "--detach", head)
        prompt_file = root / "review-prompt.md"
        prompt_file.write_text("THE REVIEW PROMPT\n")
        work = root / "work"

        # LOCAL: the repository, base, head and lists are parameters; NOTES.md is a not-code file of the change.
        # LOCAL: listed is the guard's not-code list, which has the old name of a not-code rename too; env adds to the step's.
        # LOCAL: split=False is a guard whose split gave no result: it leaves no list.
        def review_step(scope_head, findings=(one.rstrip(), two.rstrip()), nfiles_large=300, cwd=repo, base=base, head=head,
                        files="a.go\nb.go\nc.go", notcode="NOTES.md", listed=None, env=None, split=True):
            subprocess.run(["rm", "-rf", str(work)], check=True)
            work.mkdir()
            (work / "deps.ok").write_text(""), (work / "deps.missing").write_text("")
            if split:
                (work / "notcode").write_text("".join(f"{n}\n" for n in (notcode.split("\n") if listed is None else listed) if n))
            if scope_head:
                (work / "scope.json").write_text(json.dumps({"head": scope_head, "round": 1, "base": base, "base_ref": "main", "findings": list(findings)}))
            h = f"""set -euo pipefail
WORK=$1; EVENT_SHA=$2; base=$3; base_ref=main; PR_NUM=7; GITHUB_REPOSITORY=o/r; DEPS=/deps
REVIEW_LARGE_FILES={nfiles_large}; EFFORT=medium; REVIEW_PROMPT=$4; pr='{{"title": "T", "body": "B"}}'
files=$5; notcode=$6
die() {{ echo "DIE: $*"; exit 7; }}
as_codex() {{ "$@"; }}
{r_names}
{r_scope}
printf '%s' "$files" > "$WORK/files.out"; printf '%s' "$scoped" > "$WORK/scoped.var"; printf '%s' "$mark" > "$WORK/mark"
"""
            rc, o = bash(h, [work, head, base, prompt_file, files, notcode], {"BASE_SHA": base, "BASE_REF": "main", **notcode_env, **(env or {})}, cwd=cwd)
            rd = lambda f: (work / f).read_text() if (work / f).exists() else None
            return {"rc": rc, "log": o, "files": rd("files.out"), "scoped": rd("scoped.var"), "prompt": rd("prompt.md") or "", "mark": rd("mark")}

        r = review_step(prev)
        p = r["prompt"]
        check(r["rc"] == 0 and r["scoped"] == prev and r["files"] == "a.go", f"B1 the earlier head is an ancestor: scoped; the files are the fix diff's code files of the change ({r['rc']} {r['files']!r} {r['log'][-300:]})")
        check("## A scoped round" in p and f"at head {prev}" in p and f"git diff {prev} {head} -- :\\(literal\\)a.go\n" in p,
              "B2 ... the prompt says so, names the earlier head and gives the fix diff")
        e = p.split(f"BEGIN-EARLIER-{r['mark']}\n", 1)[-1].split(f"END-EARLIER-{r['mark']}", 1)[0]
        check(e == f"1. {one.rstrip()}\n\n2. {two.rstrip()}\n\n", f"B3 ... and the earlier findings, numbered and verbatim, fenced as data ({e!r})")
        check('"EARLIER <n>: FIXED"' in p and '"[earlier <n>] ..."' in p and "one you do not answer stays open" in p
              and "only the fix diff for new defects" in p and "is follow-up" in p and "never changes the verdict" in p,
              "B4 ... with the three duties: answer each finding, review the fix diff only, the rest is follow-up")
        check(p.startswith("THE REVIEW PROMPT\n") and f"- The change: git diff {base} {head} -- ." in p and "## Dependencies" in p,
              "B5 ... on top of the review prompt and the pull request's facts")
        full = review_step(None)
        check(full["rc"] == 0 and full["scoped"] == "" and full["files"] == "a.go\nb.go\nc.go" and "scoped" not in full["prompt"].lower()
              and "EARLIER" not in full["prompt"], f"B6 no scope: a full round, no scoped text in the prompt ({full['rc']} {full['log'][-200:]})")
        check(f"- The change: git diff {base} {head}\n" in review_step(None, notcode="")["prompt"], "B6 ... and with no not-code file the whole diff is named")
        for name, sha in (("is not in the checkout", GONE), ("is in the checkout but no ancestor of the head (a rebase)", aside)):
            r = review_step(sha)
            check(r["rc"] == 0 and r["scoped"] == "" and r["files"] == "a.go\nb.go\nc.go"
                  and r["prompt"].replace(r["mark"], "") == full["prompt"].replace(full["mark"], "")
                  and f"::notice::review-round scope=full: the earlier verdict's head {sha}" in r["log"] and "a full review, not a scoped one" in r["log"],
                  f"B7 the earlier head {name}: the full round's prompt, and a notice ({r['rc']} {r['log'][-300:]})")
        r = review_step(prev, nfiles_large=1)
        check(r["scoped"] == prev and "## A large change" not in r["prompt"], "B8 a scoped round is never the large-change prompt")
        git(repo, "commit", "-q", "--allow-empty", "-m", "nothing")
        head2 = git(repo, "rev-parse", "HEAD")
        git(repo, "checkout", "-q", "--detach", head)

        # ---- C, M: the scope filter, the verdict, the review body ---------------
        def decide(answer, scoped=prev, fix="a.go", findings=(one.rstrip(), two.rstrip()), unread="", blocking="", resume=False):
            subprocess.run(["rm", "-rf", str(work)], check=True)
            work.mkdir()
            (work / "findings.json").write_text(json.dumps(answer))
            (work / "unread").write_text(unread), (work / "passes").write_text("1")
            if scoped:
                (work / "scope.json").write_text(json.dumps({"head": scoped, "round": 1, "findings": list(findings)}))
            h = f"""set -euo pipefail
WORK=$1; scoped=$2; files=$3
die() {{ echo "DIE: $*"; exit 7; }}
{fok}
{r_apply}
echo APPLIED
{p_body}
echo "EVENT=$event"
"""
            env = {"EVENT_SHA": head, "BASE_SHA": base, "BASE_REF": "main", "MODEL": "gpt-test", "EFFORT": "high", "RUN_URL": "https://example.invalid/run", "PATCH_ID": "c" * 40, "HUNK_CTX": "d" * 40,
                   "ROUND": "2", "LIMIT": "5", "OWNER_RESUME": "label" if resume else "", "OWNER_RESUME_ID": "44", "TIER": "default", "TIER_RULE": "a rule",
                   "REVIEW_BLOCKING": blocking}
            rc, o = bash(h, [work, scoped or "", fix], env)
            rd = lambda f: (work / f).read_text() if (work / f).exists() else None
            ev = re.search(r"EVENT=(\S+)", o)
            return {"rc": rc, "log": o, "event": ev.group(1) if ev else None, "body": rd("body.md") or "", "kept": json.loads(rd("findings.json") or "null")}

        fixed = "EARLIER 1: FIXED\nEARLIER 2: FIXED\nAll good."
        r = decide(doc(fixed))
        check(r["rc"] == 0 and r["event"] == "APPROVED", f"C1 every earlier finding fixed, nothing new: APPROVED ({r['rc']} {r['log'][-300:]})")
        check(r["body"].startswith(f"<!-- codex-review:verdict head={head} patch={'c' * 40} ctx={'d' * 40} round=2 base={base} base_ref=main scoped={prev} -->\n"),
              f"M1 the marker carries the round as before, the base and scoped=<the earlier head> ({r['body'][:200]!r})")
        check(f"Scoped round (owner ruling 2105): the 2 earlier findings of `{prev}`" in r["body"]
              and "### Earlier findings\n\n1. fixed: P1 a blocker (`a.go:7`)\n2. fixed: P2 a nit (`b.go:3`)\n" in r["body"] and "No findings.\n" in r["body"],
              f"M2 the review says the round was scoped and lists each earlier finding's state ({r['body']!r})")
        check("## Follow-up" not in r["body"], "M3 no follow-up section when nothing is out of scope")

        out_p1 = finding("P1", "an old hole", "c.go", 9, "outside the fix")
        r = decide(doc(fixed, [out_p1]))
        b = r["body"]
        check(r["rc"] == 0 and r["event"] == "APPROVED" and r["kept"]["findings"] == [],
              f"C2 a P1 in a file the fix diff does not change is follow-up: the verdict is APPROVED ({r['event']} {r['log'][-300:]})")
        check("\n## Follow-up (not blocking)\n" in b and b.index("## Follow-up (not blocking)") > b.index("No findings.")
              and "- an old hole (`c.go:9`), noted as P1\n\n  outside the fix\n" in b and "**P1**" not in b,
              f"C3 ... listed under the follow-up heading, after the verdict's own text, not as a finding ({b!r})")
        u = decide(doc(fixed, [out_p1]), scoped=None)
        check(u["event"] == "REQUEST_CHANGES" and "scoped=" not in u["body"] and "Follow-up" not in u["body"] and "Earlier findings" not in u["body"],
              f"C4 the same answer on a full round requests changes, so C2 tests the scope ({u['event']})")

        r = decide(doc("EARLIER 1: NOT FIXED - still there\nEARLIER 2: FIXED", [finding("P3", "[earlier 1] a blocker", "a.go", 7)]))
        check(r["event"] == "REQUEST_CHANGES" and [f["priority"] for f in r["kept"]["findings"]] == ["P1"]
              and "1. not fixed: P1 a blocker" in r["body"] and "- **P1** [earlier 1] a blocker (`a.go:7`)" in r["body"],
              f"C5 an earlier P1 not fixed: REQUEST_CHANGES, at its earlier priority whatever the answer gives it ({r['event']} {r['kept']})")
        r = decide(doc("EARLIER 2: FIXED\nI did not look at the first."))
        check(r["event"] == "REQUEST_CHANGES" and "1. not answered: P1 a blocker" in r["body"] and "- **P1** [earlier 1] not answered" in r["body"],
              f"C6 an earlier P1 the reviewer does not answer stays open: REQUEST_CHANGES ({r['event']})")
        r = decide(doc("EARLIER 1: FIXED"))
        check(r["event"] == "APPROVED" and "2. not answered: P2 a nit" in r["body"] and "- **P2** [earlier 2] not answered" in r["body"],
              f"C7 an earlier P2 left open is listed and, advisory as in round one, does not block ({r['event']})")
        r = decide(doc("EARLIER 1: REGRESSED - worse now\nEARLIER 2: FIXED"))
        check(r["event"] == "REQUEST_CHANGES" and "1. regressed: P1 a blocker" in r["body"], f"C8 an earlier finding regressed: REQUEST_CHANGES ({r['event']})")
        r = decide(doc(fixed, [finding("P1", "[earlier 1] it is still wrong", "c.go", 2)]))
        check(r["event"] == "REQUEST_CHANGES" and "1. not fixed:" in r["body"] and "Follow-up" not in r["body"],
              f"C9 answered FIXED but a finding is filed under its number: open, never follow-up ({r['event']})")
        r = decide(doc(fixed + "\nEARLIER 1: NOT FIXED - on second thought"))
        check(r["event"] == "REQUEST_CHANGES", f"C10 two answers to one finding: the worse one decides ({r['event']})")
        r = decide(doc(fixed, [finding("P1", "the fix breaks x", "a.go", 3)]))
        check(r["event"] == "REQUEST_CHANGES" and "- **P1** the fix breaks x (`a.go:3`)" in r["body"] and "Follow-up" not in r["body"],
              f"C11 a P1 in the fix diff: REQUEST_CHANGES ({r['event']})")
        r = decide(doc(fixed, [finding("P1", "no file named", "", 0)]))
        check(r["event"] == "REQUEST_CHANGES", f"C12 a finding that names no file counts ({r['event']})")
        r = decide(doc(fixed, [finding("P2", "minor, in the fix", "a.go", 4), finding("P1", "[earlier 9] no such number", "c.go", 1)]))
        check(r["event"] == "APPROVED" and "- **P2** minor, in the fix" in r["body"] and "- [earlier 9] no such number (`c.go:1`), noted as P1" in r["body"],
              f"C13 a P2 in the fix diff is advisory; a number no earlier finding has is no earlier finding ({r['event']})")
        r = decide(doc(fixed, [out_p1]), unread="a.go")
        check(r["rc"] == 7 and r["event"] is None and "review incomplete: 1 changed files still unread" in r["log"],
              f"C14 a fix-diff file left unread and nothing blocking: no verdict, as before ({r['rc']} {r['log'][-200:]})")
        r = decide(doc(fixed, [out_p1]), fix="")
        check(r["event"] == "APPROVED" and "## Follow-up (not blocking)" in r["body"], "C15 a fix that changes no code file: the earlier findings alone decide")
        r = decide(doc("EARLIER 1: FIXED", [finding("P2", "[earlier 2] the nit", "b.go", 3)]), blocking="P0 P1 P2")
        check(r["event"] == "REQUEST_CHANGES", f"C16 REVIEW_BLOCKING is the blocking set of a scoped round too ({r['event']})")
        r = decide(doc(fixed), resume=True)
        check(f" round=2 resume=44 base={base} base_ref=main scoped={prev} -->" in r["body"].split("\n", 1)[0], "M4 base= and scoped= follow round= and resume=")
        check(re.match(r"<!-- codex-review:verdict head=[0-9a-f]{40} patch=[0-9a-f]{40} ctx=[0-9a-f]{40} round=2 base=[0-9a-f]{40} base_ref=main -->\n## Codex review: Request changes\n", u["body"]) is not None,
              "M5 a full round's marker carries the base and no scoped=")

        # LOCAL: ---- B9 to B13: the scope is the change's files at either head ----
        r2 = root / "src2"
        r2.mkdir()
        git(r2, "init", "-q", "-b", "main")
        for n in ("a.go", "b.go", "m.go", "old.go"):
            (r2 / n).write_text(f"package a // {n}\n" * 20)
        git(r2, "add", "."), git(r2, "commit", "-qm", "base")
        git(r2, "checkout", "-q", "-b", "pr")
        kept_b = (r2 / "b.go").read_text()
        (r2 / "a.go").write_text("package a // round one\n"), (r2 / "b.go").write_text("package a // a check\n")
        (r2 / "caf\u00e9.go").write_text("package a // one\n"), (r2 / "old.go").rename(r2 / "new.go")
        git(r2, "add", "-A"), git(r2, "commit", "-qm", "round one")
        prev2 = git(r2, "rev-parse", "HEAD")
        git(r2, "checkout", "-q", "main")
        (r2 / "m.go").write_text("package a // main moved\n")
        git(r2, "add", "."), git(r2, "commit", "-qm", "main moves")
        base2 = git(r2, "rev-parse", "HEAD")
        git(r2, "checkout", "-q", "pr"), git(r2, "merge", "-q", "--no-edit", "main")
        (r2 / "a.go").write_text("package a // fixed\n"), (r2 / "b.go").write_text(kept_b)
        (r2 / "caf\u00e9.go").write_text("package a // two\n"), (r2 / "new.go").rename(r2 / "old.go")
        git(r2, "add", "-A"), git(r2, "commit", "-qm", "fix")
        head2b = git(r2, "rev-parse", "HEAD")
        r = review_step(prev2, cwd=r2, base=base2, head=head2b, files=git(r2, "diff", "--name-only", base2, head2b), notcode="")
        got = (r["files"] or "").split("\n")
        check(r["rc"] == 0 and r["scoped"] == prev2 and "b.go" in got, f"B9 a file of round one that the fix put back to base is in scope ({r['rc']} {got} {r['log'][-300:]})")
        check("m.go" not in got, f"B10 a file only the base merge brought in is not ({got})")
        check("old.go" in got and "new.go" in got, f"B11 a rename the fix undid: both names are in scope ({got})")
        check("caf\u00e9.go" in got, f"B12 a non-ASCII name is listed raw ({got})")
        cmd = once(r"causes it: (git diff [^\n]*)\n", r["prompt"], "the fix diff command")
        rc, o = bash(cmd.replace("git diff ", "git diff --no-renames --name-only -z ", 1), cwd=r2)
        check(rc == 0 and sorted(x for x in o.split("\0") if x) == sorted(got), f"B13 the command the prompt gives shows exactly those files ({rc} {o!r})")
        # LOCAL: B14 to B17: a name with a newline stops the step; any other name is listed.
        r3 = root / "src3"
        r3.mkdir()
        git(r3, "init", "-q", "-b", "main"), git(r3, "commit", "-q", "--allow-empty", "-m", "base")
        base3 = git(r3, "rev-parse", "HEAD")
        (r3 / "a.go").write_text("package a // one\n"), (r3 / "a \t\"caf\u00e9\".go").write_text("package a\n")
        git(r3, "add", "-A"), git(r3, "commit", "-qm", "names")
        plain3 = git(r3, "rev-parse", "HEAD")
        (r3 / "two\nlines.go").write_text("package a\n")
        git(r3, "add", "-A"), git(r3, "commit", "-qm", "round one")
        prev3 = git(r3, "rev-parse", "HEAD")
        (r3 / "a.go").write_text("package a // two\n")
        git(r3, "add", "-A"), git(r3, "commit", "-qm", "fix")
        head3 = git(r3, "rev-parse", "HEAD")

        def full_files(head, no_diff=""):
            subprocess.run(["rm", "-rf", str(work)], check=True)
            work.mkdir()
            git(r3, "checkout", "-q", "--detach", head)
            return bash(f"""set -euo pipefail
shopt -s inherit_errexit
WORK=$1; EVENT_SHA=$2; BASE_SHA=$3; base_ref=main; PR_NUM=7
die() {{ echo "DIE: $*"; exit 7; }}
as_codex() {{ if [ "$2" = diff ] && [ -n "${{NO_DIFF:-}}" ]; then return 128; fi; "$@"; }}
{r_files}
printf 'FILES:%s' "$files"
""", [work, head, base3], {"NO_DIFF": no_diff}, cwd=r3)

        newline = "DIE: a changed file's name holds a newline, which this workflow cannot represent: rename the file"
        rc, o = full_files(head3)
        check(rc != 0 and newline in o and "FILES:" not in o, f"B14 a full round with a file whose name holds a newline: the step stops and says so ({rc} {o!r})")
        x = review_step(prev3, cwd=r3, base=base3, head=head3, files="a.go", notcode="")
        check(x["rc"] != 0 and newline in x["log"] and x["files"] is None, f"B15 ... and so does a scoped round ({x['rc']} {x['files']!r} {x['log'][-300:]})")
        rc, o = full_files(plain3)
        check(rc == 0 and o == "FILES:a \t\"caf\u00e9\".go\na.go", f"B16 a space, a tab, a quote and a non-ASCII letter in a name are listed raw ({rc} {o!r})")
        rc, o = full_files(plain3, no_diff="1")
        check(rc != 0 and f"DIE: cannot diff {base3}..{plain3}" in o and "FILES:" not in o, f"B17 a git diff that fails stops the step ({rc} {o!r})")
        r = decide(doc(fixed, [finding("P1", "the revert removes the check a.go needs", "b.go", 1)]), fix=r["files"])
        check(r["event"] == "REQUEST_CHANGES" and "Follow-up" not in r["body"], f"C17 a P1 in the file put back to base: REQUEST_CHANGES ({r['event']})")

        # LOCAL: ---- B18 to B25: a rename across the code boundary stays in scope, any other not-code file does not ----
        r4 = root / "src4"
        r4.mkdir()
        git(r4, "init", "-q", "-b", "main")

        def put(name, *more):
            (r4 / name).parent.mkdir(exist_ok=True)
            (r4 / name).write_text("".join(f"{name} line {i}\n" for i in range(20)) + "".join(f"{m}\n" for m in more))

        def add_line(name):
            with open(r4 / name, "a") as fh:
                fh.write("one more line\n")

        def move(old, new, edit=True):
            (r4 / new).parent.mkdir(exist_ok=True)
            (r4 / old).rename(r4 / new)
            if edit:
                add_line(new)

        for n in ("code.go", "cmd/tool.go", "docs/example.md", "docs/guide.md", "docs/plain.md"):
            put(n)
        git(r4, "add", "-A"), git(r4, "commit", "-qm", "base")
        base4 = git(r4, "rev-parse", "HEAD")

        def boundary(first, fix, notcode, old_names=(), env=None, split=True):
            """A change of code.go, docs/guide.md and first(), then fix(): the review step, scoped to the fix."""
            git(r4, "checkout", "-q", "--detach", base4)
            add_line("code.go"), add_line("docs/guide.md"), first()
            git(r4, "add", "-A"), git(r4, "commit", "-qm", "round one")
            before = git(r4, "rev-parse", "HEAD")
            fix()
            git(r4, "add", "-A"), git(r4, "commit", "-qm", "fix")
            after = git(r4, "rev-parse", "HEAD")
            changed = [n for n in git(r4, "diff", "--name-only", "-z", base4, after).split("\0") if n]
            left = [n for n in changed if n in notcode]
            if sorted(left) != sorted(notcode) or left == changed:
                fatal(f"the test's not-code list {notcode} is not of the change {changed}")
            x = review_step(before, cwd=r4, base=base4, head=after, files="\n".join(n for n in changed if n not in notcode),
                            notcode="\n".join(left), listed=[*left, *old_names], env=env, split=split)
            x["names"] = sorted(n for n in (x["files"] or "").split("\n") if n)
            return x

        def in_scope(x, want, what):
            check(x["rc"] == 0 and x["scoped"] != "" and x["names"] == sorted(want), f"{what} ({x['rc']} {x['names']} {x['log'][-300:]})")
            command = re.findall(r"causes it: (git diff [^\n]*)\n", x["prompt"])
            rc, o = bash(command[0].replace("git diff ", "git diff --no-renames --name-only -z ", 1), cwd=r4) if command else (1, "no command")
            check(rc == 0 and sorted(n for n in o.split("\0") if n) == sorted(want), f"{what.split(' ', 1)[0]} ... and the command the prompt gives shows exactly those files ({rc} {o!r})")

        nothing = lambda: None
        guide = "docs/guide.md"
        in_scope(boundary(lambda: move("docs/example.md", "cmd/example.go", edit=False), lambda: (move("cmd/example.go", "docs/example.md"), add_line(guide)),
                          [guide, "docs/example.md"]),
                 ["cmd/example.go", "docs/example.md"], "B18a the fix renames a code file back to the document it was, with edits: both names are in scope")
        in_scope(boundary(lambda: put("cmd/new.go"), lambda: move("cmd/new.go", "docs/new.md"), [guide, "docs/new.md"]),
                 ["cmd/new.go", "docs/new.md"], "B18b the fix renames a code file of round one to a document: both names are in scope")
        in_scope(boundary(nothing, lambda: move("cmd/tool.go", "docs/tool.md"), [guide]),
                 ["cmd/tool.go", "docs/tool.md"], "B18c the fix renames a code file of the base to a document: both names are in scope")
        in_scope(boundary(lambda: put("docs/new.md"), lambda: move("docs/new.md", "cmd/new.go"), [guide]),
                 ["cmd/new.go", "docs/new.md"], "B18d the fix renames a document to a code file: both names are in scope")
        in_scope(boundary(lambda: put("cmd/caf\u00e9 \"x\".go"), lambda: move("cmd/caf\u00e9 \"x\".go", "docs/caf\u00e9 \"x\".md"), [guide, "docs/caf\u00e9 \"x\".md"]),
                 ["cmd/caf\u00e9 \"x\".go", "docs/caf\u00e9 \"x\".md"], "B18e names with a space, a quote and a non-ASCII letter: both are in scope")
        in_scope(boundary(nothing, lambda: add_line(guide), [guide]), [], "B19a the fix edits a document only: nothing is in scope")
        in_scope(boundary(lambda: (put("docs/new.md"), add_line("docs/plain.md")),
                          lambda: ((r4 / "docs/new.md").unlink(), put("docs/other.md", "unlike"), git(r4, "checkout", "-q", base4, "--", "docs/plain.md"), add_line("code.go")),
                          [guide, "docs/other.md"]),
                 ["code.go"], "B19b the fix deletes a document of round one, adds one and puts one back to base: only its code file is in scope")
        in_scope(boundary(lambda: add_line("docs/plain.md"), lambda: move("docs/plain.md", "docs/moved.md"), [guide, "docs/moved.md"], ["docs/plain.md"]),
                 [], "B20a the fix renames a document of the base to another document: neither is in scope")
        in_scope(boundary(lambda: put("docs/new.md"), lambda: (move("docs/new.md", "docs/moved.md"), add_line("code.go")), [guide, "docs/moved.md"]),
                 ["code.go"], "B20b the fix renames a document of round one to another document: neither is in scope, its code file is")
        in_scope(boundary(lambda: (put("go.mod"), (r4 / "docs/link.md").symlink_to("guide.md")), lambda: ((r4 / "go.mod").unlink(), (r4 / "docs/link.md").unlink()), [guide]),
                 ["docs/link.md", "go.mod"], "B21 a dependency file or a link that the head's list does not have is code, so it is in scope")
        in_scope(boundary(lambda: put("docs/new.md"), lambda: move("docs/new.md", "docs/moved.md"), [guide, "docs/moved.md"], env={"NOT_CODE_SH": "cr_split() { return 1; }"}),
                 ["docs/moved.md", "docs/new.md"], "B22 a split that fails makes no name not-code: both names of the rename are in scope")
        x = boundary(lambda: put("cmd/new.go"), lambda: move("cmd/new.go", "docs/two\nlines.md"), [guide, "docs/two\nlines.md"])
        check(x["rc"] != 0 and newline in x["log"] and x["files"] is None, f"B23 a rename to a name that holds a newline stops the step ({x['rc']} {x['files']!r} {x['log'][-300:]})")

        # LOCAL: the head changes only code, so its not-code list is empty: boundary() edits docs/guide.md, and each fix puts it back to base.
        def back(*names):
            git(r4, "checkout", "-q", base4, "--", *names)

        in_scope(boundary(nothing, lambda: (back(guide), add_line("code.go")), []),
                 ["code.go"], "B24a the head changes only code, the fix puts a document back to base and edits a code file: only the code file is in scope")
        in_scope(boundary(nothing, lambda: back(guide), []), [], "B24b ... the fix only puts a document back: nothing is in scope")
        in_scope(boundary(lambda: add_line("cmd/tool.go"), lambda: back(guide, "cmd/tool.go"), []),
                 ["cmd/tool.go"], "B24c ... the fix puts a code file back to base too: that file stays in scope")
        in_scope(boundary(nothing, lambda: (back(guide), add_line("code.go")), [], split=False),
                 ["code.go", guide], "B24d ... the head has no split result: every name is in scope")
        in_scope(boundary(nothing, lambda: (back(guide), add_line("code.go")), [], env={"NOT_CODE_SH": "cr_split() { return 1; }"}),
                 ["code.go", guide], "B24e ... the split of the unlisted names fails: every name is in scope")

        # LOCAL: the guard's lines that write the head's not-code list.
        g_list = dedent(once(r"\n(          \[ -n \"\$CODEX_DEEP_MODEL\" \][^\n]*\n.*?\n          fi\n)", guard, "the guard's not-code list"))

        def head_list(changed, split):
            w = root / "lwork"
            subprocess.run(["rm", "-rf", str(w)], check=True)
            w.mkdir()
            rc, o = bash(f"set -euo pipefail\nWORK=$1; changed=$2; CODEX_DEEP_MODEL=m; HDR=/dev/null\ndie() {{ echo \"DIE: $*\"; exit 7; }}\n{g_list}",
                         [w, changed], {"SPLIT": json.dumps(split), "NOT_CODE_SH": "cr_split() { printf '%s\\n' \"$SPLIT\"; }\n"
                                        "cr_not_code_re() { :; }\ncr_facts() { echo null; }\ncr_gen_re() { :; }\n"})
            return rc, (w / "notcode").read_text() if (w / "notcode").exists() else None, o
        for changed, split, want, what in (("null", None, None, "the changed files are not read: the guard leaves no list"),
                                           ('[{"filename": "a.go"}]', {"code": [{"filename": "a.go"}], "not": []}, "", "every changed file is code: an empty list"),
                                           ('[{"filename": "x.md"}]', {"code": [], "not": ["x.md"]}, "x.md\n", "a document changed: the list has it")):
            rc, got, o = head_list(changed, split)
            check(rc == 0 and got == want, f"B25 {what} ({rc} {got!r} {o[-200:]})")

        # ---- N: the next round reads a scoped verdict ---------------------------
        r = decide(doc("EARLIER 1: NOT FIXED - no\nEARLIER 2: FIXED", [finding("P1", "[earlier 1] a blocker", "a.go", 7), out_p1, finding("P1", "new in the fix", "a.go", 2)]))
        s = scope([rc1, review(2, "CHANGES_REQUESTED", r["body"], commit=head)], head=head2)
        check(s is not None and s["head"] == head and s["round"] == 2 and len(s["findings"]) == 2
              and all(f.startswith("- **P1** ") for f in s["findings"]) and "an old hole" not in json.dumps(s),
              f"N1 round three is scoped to round two's open findings: no follow-up, no earlier-findings line ({s})")
        check("noted as P1" in r["body"] and "1. not fixed: P1 a blocker" in r["body"] and factory_blocking(r["body"]) == ["P1", "P1"],
              f"N3 the factory's reader (verdicts.py) counts the two open findings as blocking, not the follow-up P1 or the earlier-findings list ({factory_blocking(r['body'])})")
        r = decide(doc(fixed, [out_p1]))
        check(factory_blocking(r["body"]) == [], "N4 ... and none in a scoped approval whose only finding is a follow-up P1")
        check(scope([rc1, review(2, "APPROVED", r["body"], commit=head)], head=head2) is None,
              "N2 after a scoped approval whose only finding was follow-up, the next round is full")

        # ---- K: the Claude route -------------------------------------------------
        cls = CLAUDE.read_text()
        wait = step(job(cls, "wait"), "Wait for the Codex verdict or its unavailable marker")
        k_scope = dedent(once(r"\n(          scope=null\n          scope_base\(\) \{.*?\n          if sj=\$\(jq -er '\.REVIEW_SCOPE_JQ'.*?\n          echo \"scope=\$scope\" >> \"\$GITHUB_OUTPUT\"\n)", wait,
                              "the wait job's scope lines"))

        def wait_scope(reviews, compare, env_json=None):
            w = root / "w"
            subprocess.run(["rm", "-rf", str(w)], check=True)
            w.mkdir()
            (w / "env.json").write_text(json.dumps({"REVIEW_SCOPE_JQ": scope_jq} if env_json is None else env_json))
            (w / "rv.json").write_text(json.dumps(reviews))
            (w / "cmp.json").write_text(json.dumps(compare) if compare is not None else "")
            (w / "out").write_text("")
            h = f"""set -euo pipefail
W=$1; rv=$(cat "$W/rv.json"); round=2 base_sha={"b" * 40} base_ref=main
gha() {{ echo "$1" >> "$W/calls"; [ -s "$W/cmp.json" ] || return 1; cat "$W/cmp.json"; }}
unavailable() {{ echo "UNAVAILABLE: $1"; exit 7; }}
{k_scope}"""
            rc, o = bash(h, [w], {"REVIEWER": U, "EVENT_SHA": H2, "GITHUB_OUTPUT": str(w / "out")})
            m = re.search(r"^scope=(.*)$", (w / "out").read_text(), re.M)
            return rc, o, json.loads(m.group(1)) if m else "none", (w / "calls").read_text() if (w / "calls").exists() else ""
        rc, o, sc, calls = wait_scope([rc1], {"status": "ahead", "behind_by": 0, "ahead_by": 1})
        check(rc == 0 and sc is not None and sc != "none" and sc["head"] == H1 and len(sc["findings"]) == 2 and f"/compare/{H1}...{H2}" in calls,
              f"K1 the wait job: an earlier verdict with findings whose head is an ancestor (compare: ahead, behind 0): scoped ({rc} {o})")
        rc, o, sc, _ = wait_scope([], {"status": "ahead", "behind_by": 0})
        check(rc == 0 and sc is None and "::notice::" not in o, f"K2 ... none: a full round, no notice ({rc} {o})")
        for name, cmp in (("diverged from it", {"status": "diverged", "behind_by": 2}), ("cannot be compared", None)):
            rc, o, sc, _ = wait_scope([rc1], cmp)
            check(rc == 0 and sc is None and "::notice::review-round scope=full:" in o and "a full review, not a scoped one" in o,
                  f"K3 ... the earlier head {name}: a full round and a notice ({rc} {o})")
        rc, o, sc, calls = wait_scope([rc1], {"status": "ahead", "behind_by": 0}, env_json={})
        check(rc == 0 and sc is None and calls == "", "K4 ... a default branch whose code-review.yml has no REVIEW_SCOPE_JQ: a full round")
        big = review(1, "CHANGES_REQUESTED", codex_body(H1, 1, [item("P1", "big", body="x" * 50000)], extra=f" base={B40} base_ref=main"))
        rc, o, sc, _ = wait_scope([big], {"status": "ahead", "behind_by": 0})
        check(rc == 0 and sc is None and "too long for Claude's prompt" in o, "K5 ... findings too long for the prompt: a full round and a notice")

        fetch = once(r"\n        run: \|\n(.*?)(?=\n\S|\n        [a-z-]+:|\Z)", "\n" + step(job(cls, "review-claude"), "Read the change") + "\n", "the fetch step's run block")
        pr = {"state": "open", "draft": False, "head": {"sha": H2, "repo": {"full_name": "o/r"}}, "title": "T", "body": "x"}
        fixdiff = "diff --git a/a.go b/a.go\n--- a/a.go\n+++ b/a.go\n@@ -1 +1 @@\n-x\n+FIX\n"
        whole = "diff --git a/a.go b/a.go\n--- a/a.go\n+++ b/a.go\n@@ -1 +1 @@\n-x\n+WHOLE\n"
        B = "b" * 40

        def fetch_run(scope_value):
            d = root / "fetch"
            subprocess.run(["rm", "-rf", str(d)], check=True)
            (d / "bin").mkdir(parents=True)
            (d / "bin/curl").write_text(CURL)
            (d / "bin/curl").chmod(0o755)
            (d / "routes.json").write_text(json.dumps([["/pulls/7/reviews", 200, []], ["/pulls/7", 200, pr],
                                                        [f"/compare/{H1}...{H2}", 200, fixdiff], [f"/compare/{B}...{H2}", 200, whole]]))
            (d / "out").write_text("")
            env = {"RUNNER_TEMP": str(d), "GITHUB_OUTPUT": str(d / "out"), "GITHUB_REPOSITORY": "o/r", "PR_NUM": "7", "EVENT_SHA": H2, "BASE_SHA": B,
                   "REPO_API": "https://api.github.com/repos/o/r", "GH_READ": "tok-read", "REVIEWER": U, "STUB_DIR": str(d), "NOTCODE": "[]"}
            if scope_value is not None:
                env["SCOPE"] = scope_value
            rc, o = bash(fetch, env=env, path_dir=d / "bin")
            rd = lambda f: (d / "claude-review" / f).read_text() if (d / "claude-review" / f).exists() else ""
            return rc, o, (d / "out").read_text(), rd("prompt.md"), rd("data/change.diff"), rd("nonce").strip()
        rc, o, out, p, diff, nonce = fetch_run(json.dumps({"head": H1, "round": 1, "findings": [one.rstrip(), two.rstrip()]}))
        check(rc == 0 and "verdict=" not in out and diff == fixdiff, f"K6 a scoped Claude round reads the fix diff as change.diff ({rc} {out!r} {o[-200:]})")
        e = p.split(f"\nBEGIN-EARLIER-{nonce}\n", 1)[-1].split(f"END-EARLIER-{nonce}", 1)[0]
        check("A SCOPED ROUND (owner ruling 2105)" in p and f"at head {H1}" in p and f"Scoped round: scoped={H1}\n" in p
              and e == f"1. {one.rstrip()}\n\n2. {two.rstrip()}\n\n",
              f"K7 ... its prompt names the earlier head, has the review record it and gives the findings numbered and verbatim ({e!r})")
        check('"## Follow-up (not blocking)"' in p and "It never changes the verdict" in p and '"<n>. not fixed: <why>"' in p
              and "VERDICT: APPROVE   (every earlier P0 or P1 is fixed, the fix diff has no P0 or P1, and you saw no P0)" in p and "never for another follow-up" in p
              and "you read the whole change" not in p,
              "K8 ... each finding is answered, the rest is follow-up, and the verdict is for an unfixed finding, a P0 or P1 of the fix diff or a P0 anywhere")
        for name, v in (("no scope", None), ("a null scope", "null"), ("an empty scope", "")):
            rc, o, out, p, diff, nonce = fetch_run(v)
            check(rc == 0 and diff == whole and "SCOPED" not in p and "EARLIER" not in p and "Follow-up" not in p
                  and "VERDICT: APPROVE   (you read the whole change and found no P0 or P1)" in p and "- Review /review/change.diff (pull request #7, o/r, head " in p,
                  f"K9 {name}: the whole change and the prompt of v1.3.6 ({rc} {o[-200:]})")
        rc, o, out, p, diff, nonce = fetch_run(json.dumps({"head": "zz", "findings": ["x"]}))
        check(rc == 0 and "verdict=unavailable" in out and "the wait's scope is malformed" in out and p == "", f"K10 a malformed scope: Claude is unavailable, nothing is sent ({rc} {out!r})")

        # ---- S -------------------------------------------------------------------
        suites = once(r"\n      local suites='([^']*)'\n", src, "cr_split's template suites")
        def suite(path):
            return subprocess.run(["jq", "-n", "--arg", "re", suites, "--arg", "f", path, "$f | test($re)"], capture_output=True, text=True).stdout.strip()
        check(suite("software/templates/github-actions/testdata/code-review-v5220-tests.py") == "true"
              and suite(".github/workflows/testdata/code-review-v5220-tests.py") == "true", "S1 this suite is a template suite, so not code")
        check(suite("testdata/code-review-v5999-tests.py") == "false", "S2 a suite name the template does not ship is still code")

        # ---- W -------------------------------------------------------------------
        check(re.match(r"# code-review-template: " + V + " ", src) is not None, "W1 code-review.yml is v5.22.0 or later")
        check(re.match(r"# code-review-claude-template: " + CV + " ", cls) is not None, "W2 code-review-claude.yml is v1.3.7 or later")
        check(src.count("\n  REVIEW_SCOPE_JQ: |\n") == 1 and "REVIEW_SCOPE_JQ" in guard and "'.REVIEW_SCOPE_JQ'" in wait,
              "W3 one definition of the scope, read by the guard and by the Claude workflow")
        check('codex_pass "$WORK/prompt.md" "$limit" "$WORK/findings.json"\n' in codex and codex.index("scoped=''") < codex.index("pass_fail() {")
              and codex.index('printf \'%s\' "$passes" > "$WORK/passes"') < codex.index("jq --slurpfile sc"),
              "W4 the scope is decided before the passes and applied after them; the passes are unchanged")
        handbook = len(HERE.parents) > 3 and HERE.parent.name == "github-actions" and HERE.parents[1].name == "templates"
        # LOCAL: W5 is the handbook's: this repository does not carry CHANGELOG-code-review.md.
        if handbook:
            cl = WORKFLOW.parent / "CHANGELOG-code-review.md"
            body = cl.read_text().split("```text\n", 1)[-1] if cl.is_file() else ""
            e = ("\n" + body).split("\n# v5.22.0 ", 1)
            check(re.match(r"# " + V + " ", body) is not None and len(e) == 2 and "\n# v5.21.2 " in e[1]
                  and "code-review-v5220-tests.py" in e[1].split("\n# v5.21.2 ")[0],
                  "W5 the changelog has the v5.22.0 entry, after any later ones, naming this suite, then v5.21.2")
        rd = WORKFLOW.parent / "README.md"
        if rd.is_file():
            t = rd.read_text()
            check(re.search(r"\| `code-review\.yml` \| " + V + r" \|", t) is not None and re.search(r"\| `code-review-claude\.yml` \| " + CV + r" \|", t) is not None
                  and "testdata/code-review-v5220-tests.py" in t, "W6 the README rows are v5.22.0 and v1.3.7 or later and name this suite")
        # Docs Gate is the handbook's; a repository's copy (.github/workflows/testdata/) has none.
        docs = HERE.parents[3] / ".github" / "workflows" / "docs-ci.yml" if handbook else None
        if docs is not None and docs.is_file():
            check("testdata/code-review-v5220-tests.py" in docs.read_text(), "W7 Docs Gate runs this suite")

    print(f"{'ALL PASS' if not FAILS else f'{len(FAILS)} FAILED'} (code-review v5.22.0)")
    sys.exit(1 if FAILS else 0)


main()

#!/usr/bin/env python3
"""Headless checks: tier gate hardening and resume per Claude root. Synthetic fixtures only."""

import json
import os
import subprocess
import sys
import time

import harness
import stores

FAILED = stores.FAILED
check, results = stores.check, stores.results
WORK_SID, PERSONAL_SID = stores.WORK_SID, stores.PERSONAL_SID
CFG = dict(stores.ROOTS)

fake_herdr = stores.fake_herdr


def gate_tests(sb):
    print("gate hardening")
    herdr = fake_herdr(sb)
    proc = stores.run(sb, "search", "orchidflag", "--json", config=CFG,
                      CLAUDE_CONFIG_DIR=os.path.join(sb.root, ".claude"))
    check("CLAUDE_CONFIG_DIR cannot make a caller work-tier", results(proc).get("caller_tier") == "unknown"
          and results(proc)["results"] == [], proc.stdout[:200])

    proc = stores.run(sb, "search", "orchidflag", "--json", config=CFG, HERDR_PANE_ID="w1:p5",
                      FAKE_PANE_PIDS="999999", **herdr)
    check("a pane id the caller does not run in is not believed", results(proc).get("caller_tier") == "unknown"
          and results(proc)["results"] == [], proc.stdout[:200])

    proc = stores.run(sb, "search", "orchidflag", "--json", config=CFG, HERDR_PANE_ID="w1:p5",
                      FAKE_PANE_PIDS=str(os.getpid()), **herdr)
    rows = {r["session_id"]: r for r in results(proc)["results"]}
    check("a caller verified to run in the work pane is work-tier",
          results(proc).get("caller_tier") == "work" and rows.get(WORK_SID, {}).get("matches"), proc.stdout[:300])

    empty = os.path.join(sb.root, "emptyconf")
    os.makedirs(empty, exist_ok=True)
    proc = stores.run(sb, "search", "orchidflag", "--json", config=CFG, HERDR_PLUGIN_CONFIG_DIR=empty)
    check("another HERDR_PLUGIN_CONFIG_DIR does not switch the gate off", results(proc)["results"] == [],
          proc.stdout[:200])

    copy_dir = os.path.join(sb.root, ".claude-personal", "projects", "copied")
    os.makedirs(copy_dir, exist_ok=True)
    src = [os.path.join(d, f) for d, _, fs in os.walk(os.path.join(sb.root, ".claude", "projects"))
           for f in fs if f == WORK_SID + ".jsonl"][0]
    with open(src) as fh, open(os.path.join(copy_dir, WORK_SID + ".jsonl"), "w") as out:
        out.write(fh.read())
    proc = stores.run(sb, "search", "orchidflag", "--json", config=CFG)
    check("a session found in a work and a personal root stays work", results(proc)["results"] == [],
          proc.stdout[:300])
    os.remove(os.path.join(copy_dir, WORK_SID + ".jsonl"))

    conf_dir = os.path.join(sb.root, ".config", "herdr", "plugins", "config", "transcripts")
    with open(os.path.join(conf_dir, "config.toml"), "w") as fh:
        fh.write('claude_roots = "~/.claude@work"  # the work folder\nrestricted_tiers = "work"  # keep it\n')
    proc = stores.run(sb, "search", "orchidflag", "--json")
    check("values followed by a # comment still restrict", results(proc)["results"] == [], proc.stdout[:200])
    proc = stores.run(sb, "search", "orchidflag", "--json",
                      config={"claude_roots": "~/.claude-personal@personal", "agent_tiers": "claude = work",
                              "restricted_tiers": "work"})
    check("spaces around = in agent_tiers are ignored", "unknown" == results(proc).get("caller_tier"))

    stores.run(sb, "warm", config=CFG)
    proc = stores.run(sb, "preview", "claude:" + WORK_SID, "orchidflag", config=CFG)
    check("preview is refused outside the picker while a tier is restricted",
          proc.returncode == 2 and "orchidflag" not in proc.stdout, proc.stdout[:200])
    proc = stores.run(sb, "list", config=CFG)
    check("bare list is refused outside the picker while a tier is restricted",
          proc.returncode == 2 and "orchidflag" not in proc.stdout, proc.stdout[:200])
    proc = stores.run(sb, "preview", "claude:" + WORK_SID, "", config=CFG, TRANSCRIPTS_PICKER="1")
    check("the picker's own preview still works", proc.returncode == 0 and "orchidflag" in proc.stdout,
          proc.stdout[:200])
    proc = stores.run(sb, "preview", "claude:" + WORK_SID, "", config={})
    check("without a restricted tier preview works as upstream", proc.returncode == 0)

    for bad in ("abc", "0"):
        proc = stores.run(sb, "search", "zebrafinch", "--json", "--limit", bad, config=CFG)
        check(f"--limit {bad} is an error, not a traceback", proc.returncode == 2 and "Traceback" not in proc.stderr,
              proc.stderr[-200:])


def rereview_tests(sb):
    print("re-review")
    herdr = fake_herdr(sb)
    conf_dir = os.path.join(sb.root, ".config", "herdr", "plugins", "config", "transcripts")
    conf = os.path.join(conf_dir, "config.toml")

    def write(text):
        os.makedirs(conf_dir, exist_ok=True)
        with open(conf, "w") as fh:
            fh.write(text)

    roots = 'claude_roots = "~/.claude@work, ~/.claude-personal@personal=ccp"\n'
    write(roots + 'restricted_tiers = "work"  # keep it\n')
    stores.run(sb, "apply", "time")
    proc = stores.run(sb, "search", "orchidflag", "--json")
    check("a picker setting change keeps a commented gate key intact", results(proc)["results"] == [],
          open(conf).read())
    check("the commented gate line is kept verbatim", 'restricted_tiers = "work"  # keep it' in open(conf).read())

    for form in ("'work'", '["work"]', "[ 'work' ]"):
        write(roots + f"restricted_tiers = {form}\n")
        proc = stores.run(sb, "search", "orchidflag", "--json")
        check(f"restricted_tiers = {form} restricts", results(proc)["results"] == [], proc.stdout[:200])

    write(roots + 'restricted_tiers = "work"\n')
    ghost = "99999999-9999-4999-8999-999999999999"
    proc = stores.run(sb, "search", "orchidflag", "--json", HERDR_PANE_ID="w1:p5",
                      FAKE_PANE_PIDS=str(os.getpid()), **dict(herdr, FAKE_WORK_SID=ghost))
    check("a verified caller whose session is under no root is unknown",
          results(proc).get("caller_tier") == "unknown" and results(proc)["results"] == [], proc.stdout[:200])

    copy_dir = os.path.join(sb.root, ".claude", "projects", "copied")
    os.makedirs(copy_dir, exist_ok=True)
    src = [os.path.join(d, f) for d, _, fs in os.walk(os.path.join(sb.root, ".claude-personal", "projects"))
           for f in fs if f == PERSONAL_SID + ".jsonl"][0]
    with open(src) as fh, open(os.path.join(copy_dir, PERSONAL_SID + ".jsonl"), "w") as out:
        out.write(fh.read())
    proc = stores.run(sb, "search", "orchidflag", "--json", HERDR_PANE_ID="w1:p5",
                      FAKE_PANE_PIDS=str(os.getpid()), **dict(herdr, FAKE_WORK_SID=PERSONAL_SID))
    check("a caller whose session sits in a personal and a work root is not raised to work",
          results(proc).get("caller_tier") != "work" and results(proc)["results"] == [], proc.stdout[:200])
    os.remove(os.path.join(copy_dir, PERSONAL_SID + ".jsonl"))

    write('claude_roots = "~/.claude@unknown, ~/.claude-personal@personal"\nrestricted_tiers = "unknown"\n')
    proc = stores.run(sb, "search", "orchidflag", "--json")
    check("a tier named unknown never matches an unverified caller", results(proc)["results"] == [],
          proc.stdout[:200])
    help_text = stores.run(sb, "search", "--help").stdout
    check("search --help no longer names CLAUDE_CONFIG_DIR as a caller signal", "CLAUDE_CONFIG_DIR" not in help_text)
    write(roots + 'restricted_tiers = "work"\n')


def resume_tests(sb):
    print("resume through herdr")
    herdr = fake_herdr(sb)
    cwd = os.path.join(sb.root, "code", "ledgerapp")
    cfg = {"claude_roots": "~/.claude, ~/.claude-personal=ccp, ~/.claude-alt"}
    alt_sid = "33333333-3333-4333-8333-333333333333"
    log = os.path.join(sb.root, "fake.log")
    for sid, want, avoid in (
            (PERSONAL_SID, f"pane run w1:p9 ccp --resume {PERSONAL_SID}", "agent start"),
            (alt_sid, f"pane run w1:p9 env CLAUDE_CONFIG_DIR={os.path.join(sb.root, '.claude-alt')} claude --resume {alt_sid}",
             "agent start"),
            (WORK_SID, "agent focus w1:p5", "tab create"),
            (sb.sessions[1][0], f"-- --resume {sb.sessions[1][0]}", "pane run")):
        if os.path.exists(log):
            os.remove(log)
        where = cwd if sid != sb.sessions[1][0] else sb.sessions[1][1]
        stores.run(sb, "resume", where, "claude:" + sid, config=cfg, FAKE_HERDR_LOG=log, **herdr)
        deadline = time.time() + 5
        calls = ""
        while time.time() < deadline:
            calls = open(log).read() if os.path.exists(log) else ""
            if want in calls:
                break
            time.sleep(0.1)
        check(f"resume {sid[:8]} runs {want.split(' -- ')[0][:40]!r}", want in calls and avoid not in calls, calls)


def harness_ok():
    try:
        import pyte  # noqa: F401  (the TUI checks need it, like tests/tui.py)
    except ImportError:
        print("picker under the gate: skipped (no pyte)")
        return False
    return True


def picker_tests(sb):
    """The owner's own screen: with a tier restricted, the picker (fzf list, reload and preview,
    which run `transcripts list` and `preview`) still shows every tier's content."""
    print("picker under the gate")
    stores.run(sb, "warm", config=CFG)
    t = harness.run(sb, cols=120, rows=32)
    t.wait_idle()
    t.send("orchidflag")
    screen = t.text()
    check("the picker lists a work session by its content", "Work rollout" in screen, screen[-600:])
    check("the picker's preview shows the work content", "rollout needs" in screen, screen[-900:])
    t.send("\x15")
    t.send("zebrafinch")
    check("and personal sessions alongside", "Side project notes" in t.text())


def main():
    sb = stores.setup()
    stores.write_claude(sb, ".claude-alt", "33333333-3333-4333-8333-333333333333",
                        os.path.join(sb.root, "code", "ledgerapp"), "alt root prompt", "alt reply")
    gate_tests(sb)
    rereview_tests(sb)
    resume_tests(sb)
    if harness_ok():
        picker_tests(sb)
    print()
    if FAILED:
        print(f"{len(FAILED)} failed:")
        for name in FAILED:
            print("  " + name)
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())

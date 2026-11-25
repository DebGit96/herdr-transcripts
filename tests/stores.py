#!/usr/bin/env python3
"""Headless checks: configurable stores, the search CLI and the tier gate.

No TUI and no pyte: every check runs the plugin as a command in a sandboxed HOME.
"""

import json
import os
import subprocess
import sys

import harness

FAILED = []
PLUGIN_CMD = os.path.join(harness.PLUGIN, "transcripts")


def check(name, ok, detail=""):
    print(("  ok   " if ok else "  FAIL ") + name + ("" if ok or not detail else f"\n       {detail}"))
    if not ok:
        FAILED.append(name)


def run(sb, *args, config=None, **env):
    if config is not None:
        cfg_dir = os.path.join(sb.root, ".config", "herdr", "plugins", "config", "transcripts")
        os.makedirs(cfg_dir, exist_ok=True)
        with open(os.path.join(cfg_dir, "config.toml"), "w") as fh:
            fh.write("".join(f"{k} = {json.dumps(v)}\n" for k, v in config.items()))
    full = sb.env(**env)
    full.pop("HERDR_PANE_ID", None)
    full.pop("CLAUDE_CONFIG_DIR", None)
    full.update(env)
    return subprocess.run([PLUGIN_CMD, *args], env=full, capture_output=True, text=True, timeout=60)


def write_claude(sb, root, sid, cwd, prompt, reply, title=""):
    project = os.path.join(sb.root, root, "projects", cwd.replace("/", "-"))
    os.makedirs(project, exist_ok=True)
    os.makedirs(cwd, exist_ok=True)
    lines = [{"type": "user", "cwd": cwd, "sessionId": sid, "gitBranch": "main",
              "message": {"role": "user", "content": prompt}},
             {"type": "assistant", "cwd": cwd, "sessionId": sid,
              "message": {"role": "assistant", "content": [{"type": "text", "text": reply}]}}]
    if title:
        lines.insert(0, {"type": "ai-title", "aiTitle": title})
    path = os.path.join(project, sid + ".jsonl")
    with open(path, "w") as fh:
        for line in lines:
            fh.write(json.dumps(line, separators=(",", ":")) + "\n")
    return path


def results(proc):
    try:
        return json.loads(proc.stdout)
    except ValueError:
        return {"error": proc.stdout + proc.stderr, "results": []}


FAKE_HERDR = r'''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["FAKE_HERDR_LOG"], "a") as fh:
    fh.write(" ".join(args) + "\n")
if args[:2] == ["api", "snapshot"]:
    print(json.dumps({"result": {"snapshot": {"agents": [
        {"agent": "claude", "agent_session": {"value": os.environ["FAKE_WORK_SID"]}, "agent_status": "working",
         "cwd": "/", "pane_id": "w1:p5", "tab_id": "w1:t5"}], "panes": []}}}))
elif args[:2] == ["pane", "process-info"]:
    pids = [int(p) for p in os.environ.get("FAKE_PANE_PIDS", "").split(",") if p]
    print(json.dumps({"result": {"process_info": {"foreground_processes": [{"pid": p} for p in pids]}}}))
elif args[:2] == ["tab", "create"]:
    print(json.dumps({"result": {"root_pane": {"pane_id": "w1:p9", "tab_id": "w1:t9"}, "tab": {"tab_id": "w1:t9"}}}))
else:
    print(json.dumps({"result": {"type": "ok"}}))
'''


def fake_herdr(sb):
    """A herdr that reports the work session live in pane w1:p5 and answers process-info with
    FAKE_PANE_PIDS, so a test can be inside (its own pid) or outside that pane."""
    path = os.path.join(sb.root, "bin", "fakeherdr")
    with open(path, "w") as fh:
        fh.write(FAKE_HERDR)
    os.chmod(path, 0o755)
    return {"HERDR_BIN_PATH": path, "FAKE_WORK_SID": WORK_SID}


WORK_SID = "11111111-1111-4111-8111-111111111111"
PERSONAL_SID = "22222222-2222-4222-8222-222222222222"
ROOTS = {"claude_roots": "~/.claude@work, ~/.claude-personal@personal=ccp",
         "restricted_tiers": "work"}


def setup():
    sb = harness.sandbox("stores")
    cwd = os.path.join(sb.root, "code", "ledgerapp")
    write_claude(sb, ".claude", WORK_SID, cwd, "zebrafinch rollout plan for the work service",
                 "The zebrafinch rollout needs an orchidflag.", title="Work rollout")
    write_claude(sb, ".claude-personal", PERSONAL_SID, cwd, "zebrafinch notes for my side project",
                 "Your zebrafinch notes are in notes.md.", title="Side project notes")
    ccp = os.path.join(sb.root, "bin", "ccp")
    with open(ccp, "w") as fh:
        fh.write("#!/bin/sh\nexit 0\n")
    os.chmod(ccp, 0o755)
    return sb


def help_tests(sb):
    print("help")
    for flag in ("--help", "-h", "help"):
        proc = run(sb, flag)
        check(f"{flag} prints usage and exits 0", proc.returncode == 0 and "search" in proc.stdout, proc.stderr)
    proc = run(sb, "search", "--help")
    check("search --help documents --json", proc.returncode == 0 and "--json" in proc.stdout, proc.stderr)


def store_tests(sb):
    print("stores")
    proc = run(sb, "search", "zebrafinch", "--json", config={})
    ids = [r["session_id"] for r in results(proc)["results"]]
    check("default reads only ~/.claude", ids == [WORK_SID], f"{ids} {proc.stderr}")

    proc = run(sb, "search", "zebrafinch", "--json", config={},
               CLAUDE_CONFIG_DIR=os.path.join(sb.root, ".claude-personal"))
    ids = [r["session_id"] for r in results(proc)["results"]]
    check("CLAUDE_CONFIG_DIR replaces the default root", ids == [PERSONAL_SID], f"{ids} {proc.stderr}")

    proc = run(sb, "search", "zebrafinch", "--json", config={"claude_roots": ROOTS["claude_roots"]})
    ids = sorted(r["session_id"] for r in results(proc)["results"])
    check("claude_roots reads every listed root", ids == sorted([WORK_SID, PERSONAL_SID]), f"{ids} {proc.stderr}")

    proc = run(sb, "search", "zebrafinch", "--json",
               config={"claude_roots": "~/.claude-personal@personal=ccp"})
    ids = [r["session_id"] for r in results(proc)["results"]]
    check("a root left out of claude_roots is never read", ids == [PERSONAL_SID], f"{ids}")

    proc = run(sb, "search", "zebrafinch", "--json",
               config={"claude_roots": ROOTS["claude_roots"], "disabled_agents": "claude"})
    check("disabled_agents skips an agent at index time", results(proc)["results"] == [], proc.stdout)

    cache = os.path.join(sb.root, "elsewhere", "cache")
    run(sb, "warm", config={"cache_dir": "~/elsewhere/cache"})
    check("cache_dir moves the index", os.path.exists(os.path.join(cache, "index.bin")))
    proc = run(sb, "warm", config={}, TRANSCRIPTS_CACHE_DIR=os.path.join(sb.root, "envcache"))
    check("TRANSCRIPTS_CACHE_DIR moves the index", os.path.exists(os.path.join(sb.root, "envcache", "index.bin")))


def resume_tests(sb):
    print("resume per root")
    cfg = {"claude_roots": "~/.claude, ~/.claude-personal=ccp, ~/.claude-alt"}
    alt_sid = "33333333-3333-4333-8333-333333333333"
    cwd = os.path.join(sb.root, "code", "ledgerapp")
    write_claude(sb, ".claude-alt", alt_sid, cwd, "alt root prompt", "alt reply")
    out = {}
    for sid in (WORK_SID, PERSONAL_SID, alt_sid):
        proc = run(sb, "resume", cwd, "claude:" + sid, config=cfg, TRANSCRIPTS_DRY_RUN="1",
                   HERDR_PLUGIN_ROOT="")
        out[sid] = proc.stdout.strip()
    check("the default root resumes with claude", out[WORK_SID].endswith(f"claude --resume {WORK_SID}"), out[WORK_SID])
    check("a root with a launcher resumes with it", out[PERSONAL_SID].endswith(f"ccp --resume {PERSONAL_SID}"),
          out[PERSONAL_SID])
    alt_root = os.path.join(sb.root, ".claude-alt")
    check("another root resumes with CLAUDE_CONFIG_DIR set",
          out[alt_sid].endswith(f"env CLAUDE_CONFIG_DIR={alt_root} claude --resume {alt_sid}"), out[alt_sid])


def search_tests(sb):
    print("search")
    cfg = {"claude_roots": ROOTS["claude_roots"]}
    proc = run(sb, "search", "zebrafinch", "--json", config=cfg)
    data = results(proc)
    check("search --json has a schema version", data.get("schema") == 1, proc.stdout[:200])
    rows = {r["session_id"]: r for r in data["results"]}
    row = rows.get(PERSONAL_SID, {})
    for key in ("uid", "agent", "session_id", "title", "cwd", "modified", "tier", "live", "matches"):
        check(f"a result carries {key}", key in row, str(row)[:200])
    check("matches quote the text around the query", any("zebrafinch" in m["snippet"] for m in row.get("matches", [])))
    check("tier comes from the root", row.get("tier") == "personal" and rows.get(WORK_SID, {}).get("tier") == "work")

    proc = run(sb, "search", "zebrafinch", "--json", "--session", "claude:" + PERSONAL_SID, config=cfg)
    check("--session narrows to one session", [r["session_id"] for r in results(proc)["results"]] == [PERSONAL_SID])
    proc = run(sb, "search", "notes", "ZEBRAFINCH", "--json", config=cfg)
    check("every word must match, in any order and case",
          [r["session_id"] for r in results(proc)["results"]] == [PERSONAL_SID], proc.stdout[:200])
    proc = run(sb, "search", "zebrafinch", "nosuchword", "--json", config=cfg)
    check("one missing word means no match", results(proc)["results"] == [])
    proc = run(sb, "search", "nosuchwordanywhere", "--json", config=cfg)
    check("no match gives an empty list, exit 0", proc.returncode == 0 and results(proc)["results"] == [])
    proc = run(sb, "search", "zebrafinch", "--json", "--scope", "titles", config=cfg)
    check("--scope titles ignores the conversation", results(proc)["results"] == [], proc.stdout[:200])
    proc = run(sb, "search", "zebrafinch", config=cfg)
    check("without --json prints one line per result", proc.stdout.count("\n") == 2 and "zebrafinch" in proc.stdout,
          proc.stdout)
    proc = run(sb, "list", "--json", config=cfg)
    ids = {r["session_id"] for r in results(proc)["results"]}
    check("list --json lists sessions from every root", {WORK_SID, PERSONAL_SID} <= ids, proc.stdout[:200])


def tier_tests(sb):
    print("tier gate")
    cfg = dict(ROOTS)
    proc = run(sb, "search", "rollout", "--json", config=cfg)
    data = results(proc)
    rows = {r["session_id"]: r for r in data["results"]}
    check("an unknown caller is reported", data.get("caller_tier") == "unknown", str(data.get("caller_tier")))
    work = rows.get(WORK_SID, {})
    check("an unknown caller gets no work content",
          work.get("content_withheld") is True and "matches" not in work and "opening_prompt" not in work, str(work))
    check("an unknown caller still sees work metadata", work.get("title") == "Work rollout", str(work))
    proc = run(sb, "search", "zebrafinch", "--json", config=cfg)
    rows = {r["session_id"]: r for r in results(proc)["results"]}
    check("personal content is not restricted", rows.get(PERSONAL_SID, {}).get("matches"), str(rows.get(PERSONAL_SID)))
    proc = run(sb, "search", "orchidflag", "--json", config=cfg)
    check("restricted content is not searchable by an outside caller (no oracle)",
          results(proc)["results"] == [], proc.stdout[:300])

    proc = run(sb, "search", "zebrafinch", "--json", config=cfg,
               CLAUDE_CONFIG_DIR=os.path.join(sb.root, ".claude-personal"))
    data = results(proc)
    check("CLAUDE_CONFIG_DIR does not set the caller tier", data.get("caller_tier") == "unknown")

    proc = run(sb, "search", "orchidflag", "--json", config=cfg, HERDR_PANE_ID="w1:p5",
               FAKE_PANE_PIDS=str(os.getpid()), **fake_herdr(sb))
    data = results(proc)
    rows = {r["session_id"]: r for r in data["results"]}
    check("the agent in the calling pane sets the caller tier", data.get("caller_tier") == "work", proc.stderr)
    check("a work caller gets work content", rows.get(WORK_SID, {}).get("matches"), str(rows.get(WORK_SID)))
    check("the live session is marked", rows.get(WORK_SID, {}).get("live") == "working")
    proc = run(sb, "search", "orchidflag", "--json", "--tier", "work", config=cfg)
    check("--tier cannot raise the caller tier", "unknown" == results(proc).get("caller_tier")
          and results(proc)["results"] == [], proc.stdout[:200])

    proc = run(sb, "search", "orchidflag", "--json", config={"claude_roots": "~/.claude@work"})
    check("with no restricted_tiers nothing is withheld", results(proc)["results"]
          and "matches" in results(proc)["results"][0], proc.stdout[:200])


def retention_tests(sb):
    print("retention fix option")
    settings = os.path.join(sb.root, ".claude", "settings.json")
    if os.path.exists(settings):
        os.remove(settings)
    code = ("import importlib.util, sys; spec = importlib.util.spec_from_file_location('t', sys.argv[1]);"
            "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m);"
            "print(m.retention_fix_allowed()); print(m.apply_retention())")
    for value, allowed in ((False, False), (True, True)):
        run(sb, "header", config={"retention_fix": value})
        env = sb.env()
        env.pop("CLAUDE_CONFIG_DIR", None)
        proc = subprocess.run([sys.executable, "-c", code, os.path.join(harness.PLUGIN, "transcripts.py")],
                              env=env, capture_output=True, text=True, timeout=60)
        wrote = os.path.exists(settings)
        check(f"retention_fix = {str(value).lower()} {'writes' if allowed else 'never writes'} settings.json",
              wrote == allowed and proc.stdout.startswith(str(allowed)), proc.stdout + proc.stderr)
        if wrote:
            os.remove(settings)


def main():
    sb = setup()
    help_tests(sb)
    store_tests(sb)
    resume_tests(sb)
    search_tests(sb)
    tier_tests(sb)
    retention_tests(sb)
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

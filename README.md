# herdr-transcripts

Search your coding-agent sessions, past and live, by any word you remember,
then jump to them or resume them in a [Herdr](https://herdr.dev) tab. Search
by title, prompt, reply or tool call.

[![Find a session by a word you remember, reorder, switch to dates, narrow with a second word, and resume it in a new Herdr tab](assets/overview.gif)](assets/overview.mp4)

## Features

- Covers the main coding agents in one list
- Search words across titles, prompts, replies and tool calls
- Highlighted matches in previews
- Scores a session against your tree: what it touched, what survived
- Mouse-first like Herdr, with a key for everything
- Filters by agent and cwd
- Incremental index, pre-warmed, parallel parsing: a cold rebuild of 5 GiB
  takes a couple of seconds, a warm list about 0.2 s
- Python standard library and `fzf`

## Supported agents

[Claude Code](https://docs.anthropic.com/en/docs/claude-code),
[Codex](https://github.com/openai/codex),
[OpenCode](https://opencode.ai),
[Gemini CLI](https://github.com/google-gemini/gemini-cli),
[Droid](https://factory.ai),
[Copilot CLI](https://github.com/github/copilot-cli),
[Kimi Code](https://github.com/MoonshotAI/kimi-cli) and
[Qwen Code](https://github.com/QwenLM/qwen-code).

`Ctrl+X` toggles each agent's own skip-permissions flag, `--yolo`,
`--allow-all-tools` or `--auto high` as the agent spells it. `Ctrl+D` shows
where each agent's transcripts are read from and the exact resume command.

A session already running in Herdr shows a status chip, and `Enter` focuses it
instead of starting it again.

## Screenshots

**Searched by word across titles, prompts and replies**

![A one-word query, the sessions that mention it, and the preview with the matching message highlighted](assets/shot-search.png)

**Scoped to replies, matching what the agent said**

![The replies scope: sessions where the agent said the word, with the reply highlighted in the preview](assets/shot-replies.png)

**Scoped by agent with absolute dates**

![The list limited to codex sessions with absolute dates](assets/shot-filters.png)

**Diagnostics with retention, index state and flags**

![The diagnostics overlay: retention, transcript counts, index state, resume flags](assets/shot-diagnostics.png)

## Requirements

- Linux or macOS
- Herdr ≥ 0.7
- `fzf` ≥ 0.66
- Python ≥ 3.8
- At least one supported agent, to resume sessions

> [!NOTE]
> Debian and Ubuntu package older `fzf` versions. Install a current
> [fzf release](https://github.com/junegunn/fzf/releases) if the picker reports
> an unsupported version.

## Install

```sh
herdr plugin install hxreborn/herdr-transcripts
```

Bind a key in `~/.config/herdr/config.toml`:

```toml
[[keys.command]]
key = "ctrl+alt+f"
type = "shell"
command = "\"$HERDR_BIN_PATH\" plugin pane open --plugin transcripts --entrypoint picker"
description = "Search session transcripts"
```

Reload Herdr:

```sh
herdr server reload-config
```

## Usage

Type a word. Matches are newest first. `Enter` resumes the session in its own
directory, or focuses its pane if it's already running.

`Tab` cycles the search scope:

| Scope          | Searches                                    |
| -------------- | ------------------------------------------- |
| `conversation` | titles, prompts, and replies                |
| `titles`       | session title, directory, and branch        |
| `prompts`      | your messages                               |
| `replies`      | the assistant's messages                    |
| `tools`        | commands, paths, and patterns in tool calls |
| `everything`   | every indexed field                         |

Words match exactly, in any order. Prefix a word with `'` for fuzzy matching
or `!` to exclude it. `^` and `$` anchor a word.

`Ctrl+A` narrows to one agent, `Ctrl+P` to the current directory, and `Ctrl+O`
changes the sort order.

`./transcripts` outside Herdr runs the picker in the current terminal.

## What a session left behind

The preview checks the files a session touched against your tree:

```
9 files touched  ·  7 still there  ·  1 superseded  ·  1 unexplained
```

*Superseded* means a commit recorded the deletion. *Unexplained* means it is gone
and git never recorded it going. One batched `git log` per preview, never per row,
and it degrades to there-and-gone outside a repository. Codex is read from the
paths its own patches report, so its line misses anything written by a plain
shell command.

## Keys

| Key                | Action                                   |
| ------------------ | ---------------------------------------- |
| `Enter`            | resume                                   |
| `Esc`              | close                                    |
| `Tab`              | next scope                               |
| `Ctrl+O`           | next sort order                          |
| `Ctrl+P`           | only this directory                      |
| `Ctrl+A`           | one agent, or all of them                |
| `Ctrl+T`           | relative or absolute time                |
| `Ctrl+V`, `Ctrl+/` | toggle the preview                       |
| `Ctrl+X`           | toggle the agent's skip-permissions flag |
| `Ctrl+B`           | toggle `--chrome` (Claude Code only)     |
| `Ctrl+G`           | keys overlay                             |
| `Ctrl+D`           | diagnostics                              |

## Configuration

The picker saves scope, sort, time format, agent filter, and resume flags in
`~/.config/herdr/plugins/config/transcripts/config.toml`.

Colours come from `[theme.custom]` in the Herdr config, at `HERDR_CONFIG_PATH`
when Herdr sets it and `~/.config/herdr/config.toml` otherwise.

The same file takes these keys, edited by hand (`transcripts help` lists them):

| Key | Meaning |
|---|---|
| `claude_roots` | Comma list of Claude Code folders to read, each `path[@tier][=launcher]`. Default: `$CLAUDE_CONFIG_DIR`, else `~/.claude`. A session resumes with its root's launcher, or with `env CLAUDE_CONFIG_DIR=<root> claude` for a root other than `~/.claude`. |
| `disabled_agents` | Comma list of agents whose sessions are never read, e.g. `"copilot, gemini"`. |
| `cache_dir` | Where the index lives (default `~/.cache/herdr-transcripts`; `TRANSCRIPTS_CACHE_DIR` overrides). |
| `agent_tiers` | Comma list `agent=tier` for agents other than Claude Code. |
| `restricted_tiers` | Tiers whose content `search` and `list --json` give only to a caller of the same tier. Other callers get metadata (title, folder, branch, time) and can match only those. The picker is not affected. |
| `retention_fix` | `false` stops diagnostics from writing `cleanupPeriodDays` into `settings.json`. |

```toml
claude_roots = "~/.claude@work, ~/.claude-personal@personal=ccp"
agent_tiers = "codex=personal, copilot=work"
restricted_tiers = "work"
```

## Search from scripts and agents

`./transcripts search <query> --json` searches the index without a screen and prints
`{"schema": 1, "query", "caller_tier", "results": [...]}`. Each result has `uid`, `agent`,
`session_id`, `title`, `cwd`, `branch`, `modified`, `size`, `tier`, `live` and
`content_withheld`, plus `opening_prompt` and `matches` (`field`, `snippet`) when allowed.
`--scope`, `--agent`, `--session`, `--tier`, `--live`, `--cwd` and `--limit` narrow it;
`./transcripts search --help` has the details. `./transcripts list --json` lists every session.

The caller tier is the tier of the agent running in the calling Herdr pane. `HERDR_PANE_ID`
is believed only when the caller descends from one of that pane's foreground processes (Herdr's
`pane process-info`); otherwise, and outside Herdr, the caller is `unknown`. Nothing else raises
it: not `CLAUDE_CONFIG_DIR`, not `--tier` (a filter that never widens what a caller gets). A
session found under roots of different tiers takes the restricted one. `claude_roots`,
`agent_tiers` and `restricted_tiers` are read from
`~/.config/herdr/plugins/config/transcripts/config.toml` even when `HERDR_PLUGIN_CONFIG_DIR`
points elsewhere. While a tier is restricted, the picker's own `preview` and bare `list`
commands refuse to run outside the picker.

The picker rewrites only its own keys (scope, sort, time, agent, flags) in the config file;
the store, cache and tier keys and any comments stay as you wrote them. A caller whose own
session is under no root, or under roots of different tiers, is `unknown`, and the tier name
`unknown` never matches a caller.

What the gate is for: keeping an agent that uses this CLI from pulling another tier's
conversation text into its context by accident. It is not an operating-system boundary. A
process running as you can read the transcript files and the index under `cache_dir`
directly, fake Herdr's answers through `HERDR_BIN_PATH`, `PATH` or `HOME`, or point
`TRANSCRIPTS_CACHE_DIR` somewhere and run `warm` to get a copy of every tier's index there. Tell agents to
use `search` and `list --json` only, and never to read transcript files of another tier.

## Diagnostics

`Ctrl+D` reports dependency versions, index state, session counts, active
flags, and Claude Code transcript retention. If `cleanupPeriodDays` is 30 or
lower, diagnostics offers to set it to 3,650 in `~/.claude/settings.json` (unless
`retention_fix = false`).

The index lives in `~/.cache/herdr-transcripts`. Delete that directory, or run
`./transcripts warm`, to rebuild it.

## Development

```sh
tests/tui.py
tests/stores.py   # headless: store config, search CLI, tier gate
tests/gate.py     # headless: gate hardening, resume per Claude root
herdr plugin link .
```

## Licence

[GPL-3.0-or-later](LICENSE)

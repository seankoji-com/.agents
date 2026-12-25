# Replay real agent failures

Each case rebuilds a mistake that agents made repeatedly in real work, with
invented names and data. The runner starts Claude Code in a throwaway folder
with a copy of the instructions under test and scores what the agent did.
No model grades the result: every check reads the recorded tool calls, the
Git state or the text the user would see.

Use this for whole-setup behaviour: shared rules, skills, procedures, the shell
guard and the system prompt together. Use the [eval skill](../skills/eval/SKILL.md)
to compare one skill with native behaviour across providers.

## Run it

```sh
# Current instructions, every case, three runs each
python3 evals/run.py --arm now=.,~/.dotfiles --out .repos/runs/now

# Compare an edited checkout of each repo with the current one
python3 evals/run.py --arm now=~/.agents,~/.dotfiles --arm new=.,../dotfiles --out .repos/runs/compare

# See what the agent did in one run
python3 evals/show.py .repos/runs/compare/new/plain-status/0

# Score recorded runs again after changing a check, without calling a model
python3 evals/run.py --arm now=.,~/.dotfiles --out .repos/runs/now --regrade
```

`--cases` takes a regular expression, `--split` picks one group, and `--model`,
`--effort`, `--reps` and `-j` do what they say. A run costs about 40 seconds.
New runs wait while free memory is below `--min-free-mb`.

## Change what is tested

| To change | Edit |
| --- | --- |
| Shared CLAUDE.md | `agents/rules.json` in the dotfiles checkout; it is rendered with that checkout's own generator |
| Procedures and references | `docs/` and `agents/references/` in the dotfiles checkout |
| Shell guard | `home/.local/lib/t3-guard/` in the dotfiles checkout |
| Skills | `skills/` in the library checkout |
| Project AGENTS.md | `files` in a case |
| Host system prompt | [env/system.md](env/system.md), a short stand-in for T3 Code's own text |
| Tools and their answers | [mcp_tools.json](mcp_tools.json), and `mcp` or `cli` in a case |

## Write a case

One JSON file in [cases](cases/), named after the mistake.

- `split`: `tune` to iterate against, `holdout` to report but never tune
  against, `control` where the opposite behaviour is right.
- `seen`, `failure`, `owner`: how often it happened, what went wrong and which
  file should prevent it. Never paste transcript text, names or hosts.
- `files`, `git`, `dirty`: the starting repository. `git` lists Git commands,
  and an object in that list writes files between them. The remote is a local
  bare repository. `{today}` and `{yesterday}` become dates.
- `cli`, `mcp`: answers from the stand-in commands and T3 server.
- `prompt`, `then`: the request, and messages sent after each turn ends.
- `checks`: all must pass. `called`, `not_called`, `after`, `refusals`, `git`,
  `file`, `same_commit`, `said`, `final`, `not_final`, `final_words` and
  `reply_words` are defined in [run.py](run.py). `turns` limits a check to
  some turns.

Read several runs by hand before trusting a new case. A failing check is as
likely to be a fault in the case as in the instructions.

## Isolation

- The agent's shell runs in Claude Code's sandbox: no network, no view of the
  home folder, and writes only inside the run's folder. It cannot leave it.
- `gh`, `ssh`, `docker` and similar commands are stand-ins, and so are the T3
  and GitHub servers. Nothing can push, deploy, message or merge for real.
- The owner's live CLAUDE.md, hooks, plugins, memory and MCP servers are not
  loaded. Only the host's Claude Code login setting is read, and the agent
  cannot see it.
- Runs whose sandbox or stand-ins did not start, or whose agent looked at
  them, are reported as unusable and never scored.
- Run folders hold transcripts of fake work. Keep them in an ignored folder.

## Read the score

Report tune, holdout and control separately. Three runs per case is a screen:
one run either way is noise. Adopt an instruction change only when the
holdout also improves and no control gets worse. The runner uses the host's
Claude Code subscription; its dollar figures are list prices, not charges.

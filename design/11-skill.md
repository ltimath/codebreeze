# 11 — The agent skill

Status: built · Covers: architecture section 2 ("Agent skill", "Publisher") · Files: `skill/codebreeze/SKILL.md`; `run.py` keeps the implied layer in the output

## What it does

The skill tells an agent (Claude Code, the reviewer session, any session) how to:
1. install codebreeze;
2. draft or reuse the implied layer from the project's docs;
3. run it;
4. publish the output as one page per repository, and give the link.

It runs **on request only** ("map PR 274", "a code map of this repo"). A workflow that wants it automatic directs its agent to use it (owner, 15 Dec). It ships in this repo as a standalone skill, not tied to any project's review skill (owner, 15 Dec).

## How it's built

- **One Markdown file with skill front matter.** Projects copy `skill/codebreeze` into `.claude/skills/` (or `~/.claude/skills/`).
- **The implied layer is kept with the page:**
  - Run copies the `--implied` folder into the output as `implied/`, so publishing the output publishes it too.
  - The agent writes `sources.txt` beside it: each doc it read, with its blob id.
  - On the next request, the agent reads `implied/` back from the page and reuses it while every blob id still matches. Same docs, same map.
- **Publishing is the agent's step,** with its own page tools: republish to the repository's page if it has one, else create `<owner>/<repo> code map`. The engine only writes a folder, so other destinations need no engine change.
- **Drafting rule:** the layer says only what the docs say. A field the docs don't support is left out, and the default layer shows what the code says instead.

## Deliberately left out

Tuning of agent workflows: when to run, what to post, how often to refresh (owner, 15 Dec: "don't spend too much time on agent workflow tuning"). They can be added in use.

## Why this is the simplest design

One file of steps the agent already knows how to carry out, plus one line of engine code to keep the layer with the page.

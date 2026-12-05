---
name: year-wrapped
description: Build a Spotify-Wrapped-style animated story of someone's year with Claude, from their local Claude Code history (prompts, sessions, peak hour, projects, skills, agents, commits, most-typed words, models, a builder persona). Use when the user asks for a Claude Wrapped, a year in review of their Claude or Claude Code usage, or "my stats with Claude".
---

# Year Wrapped (Claude usage)

Turns a person's Claude Code history into a tap-through story page with animated pictures, an optional generated music loop and a shareable summary card. Every number comes from their own data. Nothing is estimated.

## What's in this skill

- `scripts/collect_stats.py` reads the session transcripts Claude Code keeps in `~/.claude/projects/**/*.jsonl` and, unless `--no-git` is set, the git history of the projects those sessions ran in. It writes one `stats.json` of aggregates. Prompt text is never written out, except short phrases (three words or fewer) typed at least 5 times.
- `scripts/build_page.py` injects `stats.json` into `assets/template.html` and writes one self-contained HTML page.
- `assets/template.html` is the story player. Cards whose data is missing are skipped on their own: no skills, fewer than 10 agents, no git repos, fewer than 3 repeated phrases, one project.

## Steps

1. **Find the history.** It lives on the machine where Claude Code runs, under `~/.claude/projects`.
   - Running in Claude Code on that machine: run the script there.
   - Running somewhere that can't read that folder (a cloud chat, or a computer where `~/.claude` is off-limits): give the user the one command below to run themselves, then ask them to attach the `stats.json` it writes. It holds counts, project folder names and short repeated phrases only.
   ```
   python3 collect_stats.py --out stats.json --since 2026-01-01 --tz <their time zone>
   ```
2. **Ask before collecting, in one short message:**
   - The name to show on the cards.
   - The date range. Default: January 1 of this year to today.
   - Projects to leave out, such as employer or client work. Pass each with `--exclude <name or path fragment>`. Rename folder names into readable ones with `--rename folder=Name`.
   - Colours: `poster` (default), `night`, `ocean` or `mono`, or their brand colours. For brand colours, edit the `:root` line of the built page.
3. **Collect:** `python3 scripts/collect_stats.py --out stats.json --since … --until … --tz … --exclude … --rename …`
4. **Review `stats.json` with the user before building.** Show the top project names and the phrases list. Remove anything they wouldn't want on a public page by deleting it from the JSON, or rerun with more `--exclude`. The persona is picked by a simple rule in the script (Conductor, Night Owl, Minimalist, Architect, Sprinter, Explorer, Builder). If a better one fits what you know about them, pass `--persona-name` and `--persona-line`.
5. **Optional extra cards** for things outside Claude Code history, such as webinars run, posts written or a community grown. Use only numbers the user gives you or that you read from their own sources. Write a JSON list like `[{"kicker":"Meanwhile, at the community","big":"195","text":"members by December.","bg":"c3"}]` and pass `--extra extra.json`.
6. **Build:** `python3 scripts/build_page.py --stats stats.json --name "<name>" --out wrapped.html --palette poster`
7. **Check it** at phone size before handing it over. If Playwright is available, screenshot each card (`wrapped.html#slide-N`, 1-based) and look for text running off a card or overlapping a picture.
8. **Deliver.** Where an artifact tool is available, publish `wrapped.html` as an artifact, so they get a private link they can share. Otherwise send the file. Tell them the summary card has a Copy button for a ready-made post line.

## Rules

- Never estimate or round up a number that the data doesn't show. If a count looks off, such as zero prompts in a month they know they worked, say so and check the date range and time zone before building.
- What the history covers: Claude Code sessions on that one machine only. claude.ai chats, other computers and deleted sessions aren't in it. The footnote on the summary card says so; keep it, or replace it with `--source-note`.
- Commits count only those by the repo's configured `user.email`, across all branches. "Co-signed by Claude" means a `Co-Authored-By: Claude` line in the commit message.
- Agents are `Task` or `Agent` tool calls. Code reviewers are agent types whose name contains "review". Skills are `Skill` tool calls, with the plugin prefix dropped.
- Keep employer and client work out unless the user says otherwise. Ask once, in step 2.
- The music loop is generated in the browser and stays off until the viewer taps "Play with sound".

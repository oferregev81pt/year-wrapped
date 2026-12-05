# year-wrapped

A Spotify-Wrapped-style story of your year with Claude Code, built from your own history.

![Preview of the story cards, made from sample data](docs/preview.png)

Every number comes from the session transcripts Claude Code keeps on your computer and the git history of your projects. Nothing is estimated. Prompt text never leaves your machine, except short phrases (three words or fewer) that you typed at least 5 times. You review those before anything is built.

## The cards

- Prompts and sessions, drawn as a field of dots
- Your biggest month and biggest day, as a skyline of daily bars
- Your peak hour on a 24-hour clock, with the after-midnight prompts marked
- Top projects and top skills
- Agents you sent out, with code reviewers highlighted
- Commits shipped, and how many Claude co-signed
- Your greatest hits: the words you typed most
- Most-used model, tokens and tool calls
- A builder persona: Conductor, Night Owl, Minimalist, Architect, Sprinter, Explorer or Builder
- A summary card with a Copy button

A card is skipped when its data is missing. You can add your own cards for things outside Claude Code, like webinars or posts. An optional music loop is generated in the browser and stays off until the viewer taps "Play with sound".

## Use it as a skill

Copy the folder into your skills directory (for Claude Code, `~/.claude/skills/year-wrapped`), then ask Claude for "my Claude Wrapped". The skill asks for your name, the date range and which projects to leave out, then collects, shows you the list, builds and checks the page.

## Use it by hand

```bash
python3 scripts/collect_stats.py --out stats.json --since 2026-01-01 --tz Asia/Jerusalem \
  --exclude client-work --rename my-repo="My App"
python3 scripts/build_page.py --stats stats.json --name "Dana" --out wrapped.html --palette poster
```

Open `wrapped.html` in a browser. Palettes: `poster`, `night`, `ocean`, `mono`. Run `--help` on either script for every option, including `--persona-name`, `--extra` for your own cards and `--no-git`.

Python 3.9 or newer. No packages to install. Git is used only for the commit card.

## What it counts

- **Prompts:** messages you typed in main sessions, not tool results, sub-agent turns or system messages.
- **Agents:** `Task` / `Agent` tool calls. Code reviewers are agent types whose name contains "review".
- **Skills:** `Skill` tool calls, with any plugin prefix dropped.
- **Commits:** by the repo's configured `user.email`, across all branches. "Co-signed" means a `Co-Authored-By: Claude` line.

It covers Claude Code on one computer only. claude.ai chats, other machines and deleted sessions aren't included.

## Sample

`docs/sample.html` is a full story built from made-up data.

## License

MIT

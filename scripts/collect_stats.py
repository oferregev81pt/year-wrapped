#!/usr/bin/env python3
"""Collect "Wrapped"-style usage stats from local Claude Code history.

Reads the session transcripts Claude Code keeps under ~/.claude/projects
(one JSONL file per session) and, optionally, the git history of the projects
those sessions ran in. Writes one JSON file of aggregates. No prompt text is
written out except short phrases (three words or fewer) that were typed at
least --min-phrase times.

Usage:
  python3 collect_stats.py --out stats.json [--since 2026-01-01] [--until 2026-12-31]
         [--tz Asia/Jerusalem] [--exclude work-repo --exclude client-x]
         [--rename old=New] [--history ~/.claude/projects] [--no-git]
"""
import argparse, collections, datetime as dt, glob, json, os, re, subprocess, sys

try:
    from zoneinfo import ZoneInfo
except ImportError:  # Python < 3.9
    ZoneInfo = None

NOISE_PREFIXES = ("<command-", "<local-command", "<system-reminder", "caveat:", "[request interrupted",
                  "<bash-", "<task-notification", "<user-memory", "this session is being continued")


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--history", default=os.path.expanduser("~/.claude/projects"))
    p.add_argument("--out", default="stats.json")
    p.add_argument("--since", help="YYYY-MM-DD, inclusive (default: Jan 1 of this year)")
    p.add_argument("--until", help="YYYY-MM-DD, inclusive (default: today)")
    p.add_argument("--tz", help="IANA time zone for hours and days (default: this machine's)")
    p.add_argument("--exclude", action="append", default=[], help="project name or path fragment to leave out (repeatable)")
    p.add_argument("--rename", action="append", default=[], help="old=New display name for a project (repeatable)")
    p.add_argument("--min-phrase", type=int, default=5)
    p.add_argument("--no-git", action="store_true", help="skip commit counting")
    return p.parse_args()


def to_local(ts, tz):
    try:
        t = dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except Exception:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return t.astimezone(tz) if tz else t.astimezone()


def prompt_text(msg):
    """Return the typed text of a user message, or None for tool results and system noise."""
    c = msg.get("content")
    if isinstance(c, str):
        text = c
    elif isinstance(c, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
            return None
        text = " ".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    else:
        return None
    text = text.strip()
    if not text or text.lower().startswith(NOISE_PREFIXES):
        return None
    return text


def norm_phrase(text):
    t = re.sub(r"[^\w\s'\-]", " ", text.lower(), flags=re.UNICODE)
    words = t.split()
    return " ".join(words) if 0 < len(words) <= 3 else None


def project_name(cwd, renames):
    if not cwd:
        return "unknown"
    name = os.path.basename(cwd.rstrip("/\\")) or cwd
    return renames.get(name, name)


def excluded(cwd, name, patterns):
    hay = f"{cwd or ''} {name}".lower()
    return any(p.lower() in hay for p in patterns)


def collect(args):
    tz = ZoneInfo(args.tz) if (args.tz and ZoneInfo) else None
    today = dt.datetime.now(tz).date() if tz else dt.date.today()
    since = dt.date.fromisoformat(args.since) if args.since else dt.date(today.year, 1, 1)
    until = dt.date.fromisoformat(args.until) if args.until else today
    renames = dict(r.split("=", 1) for r in args.rename if "=" in r)

    files = glob.glob(os.path.join(args.history, "**", "*.jsonl"), recursive=True)
    if not files:
        sys.exit(f"No Claude Code history found under {args.history}")

    prompts = 0
    daily = collections.Counter(); hours = collections.Counter(); weekdays = collections.Counter()
    months = collections.Counter(); proj_prompts = collections.Counter(); phrases = collections.Counter()
    short_prompts = 0; prompt_words = 0
    sessions = set(); sessions_by_day = collections.defaultdict(set)
    models = collections.Counter(); seen_msgs = set(); seen_tools = set()
    tool_calls = 0; out_tokens = 0
    skills = collections.Counter(); agents = collections.Counter(); agent_total = 0
    cwds = {}  # cwd -> first seen
    first = last = None

    for path in files:
        try:
            fh = open(path, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                try:
                    e = json.loads(line)
                except Exception:
                    continue
                if not isinstance(e, dict):
                    continue
                ts = e.get("timestamp")
                if not ts:
                    continue
                t = to_local(ts, tz)
                if not t or not (since <= t.date() <= until):
                    continue
                cwd = e.get("cwd")
                name = project_name(cwd, renames)
                if excluded(cwd, name, args.exclude):
                    continue
                msg = e.get("message") or {}
                side = bool(e.get("isSidechain"))
                kind = e.get("type")

                if kind == "user" and not side and not e.get("isMeta"):
                    text = prompt_text(msg)
                    if text is None:
                        continue
                    prompts += 1
                    d = t.date().isoformat()
                    daily[d] += 1; hours[t.hour] += 1; weekdays[t.strftime("%A")] += 1
                    months[t.strftime("%Y-%m")] += 1; proj_prompts[name] += 1
                    n = len(text.split()); prompt_words += n
                    if n <= 3:
                        short_prompts += 1
                    ph = norm_phrase(text)
                    if ph:
                        phrases[ph] += 1
                    sid = e.get("sessionId")
                    if sid:
                        sessions.add(sid); sessions_by_day[d].add(sid)
                    if cwd:
                        cwds.setdefault(cwd, d)
                    first = min(first, t) if first else t
                    last = max(last, t) if last else t

                elif kind == "assistant":
                    mid = msg.get("id") or e.get("uuid")
                    if mid and mid not in seen_msgs:
                        seen_msgs.add(mid)
                        model = msg.get("model")
                        if model and not model.startswith("<"):
                            models[model] += 1
                        out_tokens += int((msg.get("usage") or {}).get("output_tokens") or 0)
                    for b in msg.get("content") or []:
                        if not isinstance(b, dict) or b.get("type") != "tool_use":
                            continue
                        tid = b.get("id")
                        if tid in seen_tools:
                            continue
                        seen_tools.add(tid); tool_calls += 1
                        tname = b.get("name", ""); inp = b.get("input") or {}
                        if tname in ("Task", "Agent"):
                            agent_total += 1
                            agents[inp.get("subagent_type") or "general-purpose"] += 1
                        elif tname == "Skill":
                            s = inp.get("skill") or inp.get("command") or inp.get("name")
                            if s:
                                skills[str(s).split(":")[-1]] += 1

    if not prompts:
        sys.exit("History found, but no prompts in the chosen date range.")

    commits = collect_commits(cwds, since, until, renames, args.exclude) if not args.no_git else None

    busiest_day, busiest_n = max(daily.items(), key=lambda kv: kv[1])
    multi_day, multi_n = max(((d, len(s)) for d, s in sessions_by_day.items()), key=lambda kv: kv[1], default=(None, 0))
    peak_hour = max(range(24), key=lambda h: hours[h])
    month_list = sorted(months.items())
    top_month, top_month_n = max(month_list, key=lambda kv: kv[1])
    reviewers = sum(v for k, v in agents.items() if "review" in k.lower())
    after_midnight = sum(hours[h] for h in range(0, 5))

    stats = {
        "range": {"since": since.isoformat(), "until": until.isoformat(),
                  "first_prompt": first.date().isoformat(), "last_prompt": last.date().isoformat()},
        "prompts": prompts, "sessions": len(sessions), "active_days": len(daily),
        "short_prompts": short_prompts, "short_share": round(short_prompts / prompts, 3),
        "avg_words": round(prompt_words / prompts, 1),
        "daily": dict(sorted(daily.items())), "months": dict(month_list),
        "top_month": {"month": top_month, "prompts": top_month_n},
        "busiest_day": {"date": busiest_day, "prompts": busiest_n},
        "most_sessions_day": {"date": multi_day, "sessions": multi_n},
        "hours": [hours[h] for h in range(24)], "peak_hour": {"hour": peak_hour, "prompts": hours[peak_hour]},
        "after_midnight": after_midnight,
        "weekdays": dict(weekdays.most_common()), "top_weekday": weekdays.most_common(1)[0][0],
        "projects": [{"name": k, "prompts": v} for k, v in proj_prompts.most_common(12)],
        "project_count": len(proj_prompts),
        "skills": [{"name": k, "runs": v} for k, v in skills.most_common(10)],
        "skill_runs": sum(skills.values()), "skill_count": len(skills),
        "agents": agent_total, "agent_types": [{"name": k, "runs": v} for k, v in agents.most_common(8)],
        "reviewer_agents": reviewers,
        "models": [{"name": k, "replies": v} for k, v in models.most_common(6)],
        "replies": sum(models.values()), "tool_calls": tool_calls, "output_tokens": out_tokens,
        "phrases": [{"text": k, "count": v} for k, v in phrases.most_common(8) if v >= args.min_phrase],
        "commits": commits,
    }
    stats["persona"] = pick_persona(stats)
    return stats


def collect_commits(cwds, since, until, renames, exclude):
    roots = {}
    for cwd in cwds:
        if not os.path.isdir(cwd):
            continue
        try:
            root = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"], capture_output=True,
                                  text=True, timeout=10).stdout.strip()
        except Exception:
            continue
        if root:
            roots[root] = True
    if not roots:
        return None
    total = co = 0; per = collections.Counter()
    for root in roots:
        name = project_name(root, renames)
        if excluded(root, name, exclude):
            continue
        try:
            email = subprocess.run(["git", "-C", root, "config", "user.email"], capture_output=True,
                                   text=True, timeout=10).stdout.strip()
            cmd = ["git", "-C", root, "log", "--all", f"--since={since.isoformat()}",
                   f"--until={until.isoformat()} 23:59:59", "--pretty=format:%H%x1f%B%x1e"]
            if email:
                cmd.insert(5, f"--author={email}")
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout
        except Exception:
            continue
        seen = set()
        for rec in out.split("\x1e"):
            if "\x1f" not in rec:
                continue
            h, body = rec.strip().split("\x1f", 1)
            if h in seen:
                continue
            seen.add(h); total += 1; per[name] += 1
            if re.search(r"co-authored-by:\s*claude", body, re.I):
                co += 1
    if not total:
        return None
    return {"total": total, "claude_coauthored": co, "repos": len(per),
            "per_repo": [{"name": k, "commits": v} for k, v in per.most_common(10)]}


def pick_persona(s):
    """A playful label from the numbers. The model may override it with a better-fitting one."""
    p = s["prompts"]
    hours = s["hours"]; night = s["after_midnight"] / p
    top_share = s["top_month"]["prompts"] / p
    plan_skills = sum(k["runs"] for k in s["skills"] if re.search(r"brainstorm|plan|spec|prd", k["name"], re.I))
    if s["agents"] >= max(200, p * 0.3):
        return {"name": "The Conductor", "line": f"You cue the players: {s['agents']:,} agents sent out, and a short 'merge' to end the piece."}
    if night >= 0.15:
        return {"name": "The Night Owl", "line": f"{s['after_midnight']:,} prompts after midnight. The best ideas don't keep office hours."}
    if s["short_share"] >= 0.3:
        return {"name": "The Minimalist", "line": f"{round(s['short_share'] * 100)}% of your prompts were three words or fewer. You say less and ship more."}
    if s["skill_runs"] and plan_skills / max(1, s["skill_runs"]) >= 0.3:
        return {"name": "The Architect", "line": "You think, then plan, then build. In that order, every time."}
    if top_share >= 0.35:
        return {"name": "The Sprinter", "line": f"{round(top_share * 100)}% of your year landed in a single month."}
    if s["project_count"] >= 8:
        return {"name": "The Explorer", "line": f"{s['project_count']} different projects. You never stay in one place for long."}
    return {"name": "The Builder", "line": "Steady, every week, project after project."}


if __name__ == "__main__":
    a = parse_args()
    data = collect(a)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(f"Wrote {a.out}: {data['prompts']:,} prompts, {data['sessions']:,} sessions, "
          f"{data['active_days']} active days, persona {data['persona']['name']}")

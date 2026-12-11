"""Build and store Atlas's scheduled morning briefing."""
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from atlas.agent import run_agent
from atlas.calendar_review import run_calendar
from atlas.gmail import MailError, run_mail


def build_briefing(model):
    sections = []
    available = False
    for name, fetch in (
        ("Calendar", run_calendar),
        ("Inbox", lambda: run_mail(model)),
    ):
        try:
            result = fetch()
        except MailError as exc:
            sections.append(f"## {name} unavailable\n\n{exc}")
        except Exception:
            sections.append(f"## {name} unavailable\n\nCheck the connection and try again.")
        else:
            sections.append(result if name == "Calendar" else f"# Inbox review\n\n{result}")
            available = True
    return "\n\n".join(sections), available


GOOGLE_SKILLS = {"calendar-agenda", "daily-planning", "inbox-triage", "meeting-prep"}


def run_briefing_skill(model, skill, request):
    if skill.name == "inbox-triage":
        briefing = run_mail(model)
    elif skill.name == "calendar-agenda":
        sections = []
        for tomorrow in (False, True):
            try:
                sections.append(run_calendar(tomorrow=tomorrow))
            except MailError as exc:
                label = "Tomorrow" if tomorrow else "Today"
                sections.append(f"## {label} unavailable\n\n{exc}")
        briefing = "\n\n".join(sections)
    else:
        briefing, available = build_briefing(model)
        if not available:
            return briefing
    return run_agent(
        model, f"{request}\n\nBriefing data:\n{briefing}", [], skill=skill,
    )


def read_state(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def briefing_path():
    return Path.home() / ".atlas" / "briefing.json"


def show_briefing():
    state = read_state(briefing_path())
    parts = []
    if "briefing" in state:
        stamp = datetime.fromisoformat(state["generated_at"]).astimezone()
        age = (datetime.now().astimezone() - stamp).days
        age_label = f" · {age} day(s) old" if age > 0 else ""
        parts.append(f"Saved {stamp:%Y-%m-%d %H:%M %Z}{age_label}\n\n{state['briefing']}")
    if "last_failure" in state:
        parts.append(
            f"## Scheduled run failed\n\n{state['last_failure']}\n\n{state['error']}"
        )
    return "\n\n".join(parts) or "No scheduled briefing has been saved yet."


def save_state(path, state):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output:
        temp = Path(output.name)
        try:
            json.dump(state, output, ensure_ascii=False)
            output.flush()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def run_scheduled(model):
    import fcntl

    path = briefing_path()
    path.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
    lock_path = path.with_suffix(".lock")
    with os.fdopen(os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600), "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now = datetime.now().astimezone()
        state = read_state(path)
        if state.get("date") == now.date().isoformat():
            return True
        briefing, available = build_briefing(model)
        if not available:
            state.update(last_failure=now.strftime("%Y-%m-%d %H:%M %Z"), error=briefing)
            save_state(path, state)
            return False
        save_state(path, {
            "date": now.date().isoformat(), "generated_at": now.isoformat(), "briefing": briefing,
        })
    try:
        subprocess.run(
            ["notify-send", "Atlas briefing ready", "Open Atlas and run /briefing."],
            timeout=5, check=False, capture_output=True,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass
    return True

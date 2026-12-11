"""Read a day's Google Calendar agenda."""
import re
from datetime import datetime, time, timedelta
from urllib.parse import quote

import httpx2

from atlas.gmail import (
    CALENDAR_EVENT_SCOPES, CALENDAR_LIST_SCOPE, CALENDAR_SCOPE, TASKS_SCOPE,
    GoogleConnection, MailError,
)


API = "https://www.googleapis.com/calendar/v3"
TASKS_API = "https://tasks.googleapis.com/tasks/v1"


def pages(client, credentials, path, params, *, api=API):
    while True:
        response = client.get(api + path, params=params, headers={
            "Authorization": f"Bearer {credentials.token}",
        })
        if response.status_code == 401:
            raise MailError("Google authorization expired. Update access with /connect.")
        response.raise_for_status()
        page = response.json()
        yield from page.get("items", [])
        token = page.get("nextPageToken")
        if not token:
            return
        params = {**params, "pageToken": token}


def markdown_text(value):
    return re.sub(r"([\\`*_{}\[\]()<>#!|~$])", r"\\\1", " ".join(value.split()))


def agenda(client, credentials, *, tomorrow=False, day=None):
    if day is None:
        day = datetime.now().date() + timedelta(days=int(tomorrow))
    start = datetime.combine(day, time.min).astimezone()
    end = datetime.combine(day + timedelta(days=1), time.min).astimezone()
    params = {
        "timeMin": start.isoformat(), "timeMax": end.isoformat(),
        "singleEvents": "true", "orderBy": "startTime", "showDeleted": "false",
        "fields": "nextPageToken,items(status,start,end,summary,iCalUID,attendees(self,responseStatus))",
    }
    scopes = credentials.scopes or ()
    full_access = CALENDAR_SCOPE in scopes and CALENDAR_LIST_SCOPE in scopes
    calendars = [{"id": "primary", "primary": True}]
    if full_access:
        calendars = [
            entry for entry in pages(client, credentials, "/users/me/calendarList", {
                "minAccessRole": "reader", "showHidden": "false",
                "fields": "nextPageToken,items(id,summary,summaryOverride,primary,selected,hidden)",
            })
            if not entry.get("hidden") and entry.get("selected", entry.get("primary", False))
        ]
        calendars.sort(key=lambda entry: not entry.get("primary", False))
    all_day = []
    timed = []
    seen = set()
    for calendar in calendars:
        calendar_id = quote(calendar["id"], safe="")
        for event in pages(client, credentials, f"/calendars/{calendar_id}/events", params):
            if event.get("status") == "cancelled" or any(
                attendee.get("self") and attendee.get("responseStatus") == "declined"
                for attendee in event.get("attendees", [])
            ):
                continue
            event_start = event.get("start", {})
            instance = event_start.get("date") or event_start.get("dateTime")
            uid = event.get("iCalUID")
            if uid and (uid, instance) in seen:
                continue
            if uid:
                seen.add((uid, instance))
            title = markdown_text(event.get("summary") or "Untitled event")
            if not calendar.get("primary"):
                name = markdown_text(calendar.get("summaryOverride") or calendar.get("summary") or "Other calendar")
                title = f"{title} ({name})"
            if "date" in event_start:
                all_day.append(f"- All day · {title}")
            elif "dateTime" in event_start:
                begins = datetime.fromisoformat(event_start["dateTime"].replace("Z", "+00:00"))
                ends = datetime.fromisoformat(event["end"]["dateTime"].replace("Z", "+00:00"))
                first = max(begins, start).astimezone().strftime("%H:%M")
                last = "24:00" if ends >= end else ends.astimezone().strftime("%H:%M")
                timed.append((begins, f"- {first}–{last} · {title}"))
    label = "tomorrow" if tomorrow else "today"
    entries = all_day + [line for _, line in sorted(timed)]
    if not full_access:
        entries = (entries or [f"No events {label} on your primary calendar."]) + [
            "\nOnly the primary calendar was checked. Use /connect → Google → Update Google access to include other calendars."
        ]
    return f"## Calendar {label}\n\n" + ("\n".join(entries) or f"No events {label} on your visible calendars.")


def task_agenda(client, credentials, day, label):
    due = day.isoformat()
    next_day = (day + timedelta(days=1)).isoformat()
    entries = []
    for task_list in pages(client, credentials, "/users/@me/lists", {
        "fields": "nextPageToken,items(id,title)", "maxResults": 100,
    }, api=TASKS_API):
        list_id = quote(task_list["id"], safe="")
        for task in pages(client, credentials, f"/lists/{list_id}/tasks", {
            "dueMin": f"{due}T00:00:00Z", "dueMax": f"{next_day}T00:00:00Z",
            "showCompleted": "false", "showDeleted": "false", "showAssigned": "true",
            "fields": "nextPageToken,items(title,due,status)", "maxResults": 100,
        }, api=TASKS_API):
            # Google Tasks stores a due date without a time of day.
            if task.get("status") != "completed" and (task.get("due") or "")[:10] == due:
                title = markdown_text(task.get("title") or "Untitled task")
                list_name = markdown_text(task_list.get("title") or "Tasks")
                entries.append(f"- {title} ({list_name})")
    return f"## Tasks due {label}\n\n" + ("\n".join(entries) or f"No open tasks due {label}.")


def daily_agenda(client, credentials, *, tomorrow=False):
    day = datetime.now().date() + timedelta(days=int(tomorrow))
    label = "tomorrow" if tomorrow else "today"
    scopes = set(credentials.scopes or ())
    sections = []
    if scopes.intersection(CALENDAR_EVENT_SCOPES):
        try:
            sections.append(agenda(client, credentials, tomorrow=tomorrow, day=day))
        except httpx2.HTTPError:
            sections.append("## Calendar unavailable\n\nCould not load events from Google Calendar.")
    else:
        sections.append("## Calendar unavailable\n\nUse /connect to grant Calendar access.")
    if TASKS_SCOPE in scopes:
        try:
            sections.append(task_agenda(client, credentials, day, label))
        except httpx2.HTTPStatusError as exc:
            if exc.response.status_code == 403:
                sections.append("## Tasks unavailable\n\nEnable the Google Tasks API for the Atlas OAuth project and check Tasks access in /connect.")
            else:
                sections.append("## Tasks unavailable\n\nCould not load tasks from Google.")
        except httpx2.HTTPError:
            sections.append("## Tasks unavailable\n\nCould not load tasks from Google.")
    else:
        sections.append("## Tasks unavailable\n\nUse /connect → Google → Update Google access to include Google Tasks.")
    return "\n\n".join(sections)


def run_calendar(*, tomorrow=False):
    return GoogleConnection().fetch(
        (*CALENDAR_EVENT_SCOPES, TASKS_SCOPE),
        lambda client, credentials: daily_agenda(client, credentials, tomorrow=tomorrow),
    )

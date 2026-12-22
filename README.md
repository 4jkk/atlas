# Atlas

```text
   ___  ________   ___   ____
  / _ |/_  __/ /  / _ | / __/
 / __ | / / / /__/ __ |_\ \
/_/ |_|/_/ /____/_/ |_/___/
```

Atlas is a terminal AI assistant with streaming replies, persistent conversation
history, and in-chat approval for terminal commands.

## Getting started

Use a local or self-hosted OpenAI-compatible chat-completions endpoint. Set the base URL and
model ID from your service in a `.env` file at the root of the checkout,
or export the variables in your shell. Leave the key blank for a server
that accepts unauthenticated requests.

```dotenv
ATLAS_BASE_URL=http://127.0.0.1:8080/v1
ATLAS_MODEL=your-model-id
ATLAS_API_KEY=
```

Set `ATLAS_PROVIDER` if you want a custom provider name in the sidebar.
For llama.cpp, start `llama-server -m /path/to/model.gguf --host 127.0.0.1 --port 8080 --alias your-model-id`.
Use a tool-calling capable model. Remote inference requires HTTPS and explicit
`ATLAS_ALLOW_REMOTE_MODEL=1`, including Azure OpenAI. For private VPS inference,
use an authenticated HTTPS endpoint that you control or an SSH tunnel to a
loopback endpoint.

With Python 3.10 or newer and `uv` installed, set up the launcher once from
the Atlas checkout.

```sh
mkdir -p ~/.local/bin
ln -s "$PWD/scripts/atlas" ~/.local/bin/atlas
```

Keep `~/.local/bin` on your `PATH`, then run `atlas` from any directory.
The launcher loads `.env` and the optional `config.yaml` from the checkout. Type
`/quit` to exit. Use `clear` or `/clear` to clear the visible transcript immediately.
The cleared view persists across restarts. Atlas keeps the saved chat and uses
it as conversation context.

## Gmail review beta

Configured Atlas release wheels include the Google desktop OAuth client.
Launch Atlas and open `/connect` to sign in. Source checkouts can use
`~/.atlas/google-desktop-client.json` or set `ATLAS_GOOGLE_CLIENT_FILE` for development.
Maintain the desktop client outside Git. To build a configured release from HEAD:

```sh
python scripts/build-release.py --client-file ~/.atlas/google-desktop-client.json
```

The released wheel contains desktop client metadata that recipients can extract.
User access and refresh tokens are stored in the OS credential store.
See [privacy and network access](docs/privacy.md).

Atlas requires a writable OS credential store, such as Secret Service on Linux, Keychain on macOS, or Windows Credential Locker. Plaintext and unavailable backends are rejected.
It checks the store before opening sign-in and saves the refresh token there.
After restarting, reuse the same Atlas OAuth client and unlock the same
credential store. The account remains connected until Google access expires
or is revoked, or you disconnect it.

Run `/connect`, select **Google**, and sign in through your browser. The
same Google connection supplies Gmail and Calendar, based on the permissions
you grant. Use `/connect` to see the connected address, update access, or
disconnect. Existing Gmail users can update access with the same account to
add Calendar. Use `/review` for the inbox briefing.

Atlas requests read-only Gmail access. Running `/review` sends selected
email excerpts to the same model provider configured for chat. Reviews and
excerpts stay out of saved chat history. Before public distribution, include
this data flow in Google's verification submission and complete any required
assessment for hosted processing.


## Calendar and morning briefing

Add the `https://www.googleapis.com/auth/calendar.events.readonly` and
`https://www.googleapis.com/auth/calendar.calendarlist.readonly` scopes to the
Google app in **Google Auth Platform → Data Access**. Atlas also
requests your Google email address to verify the connected account. Start
Atlas normally, then open `/connect` to sign in or update access. Use `/today` or `/tomorrow`
for the calendars visible in Google Calendar, and `/review` for both your calendar and inbox.

To include tasks, enable the **Google Tasks API** in the same Cloud project,
add `https://www.googleapis.com/auth/tasks.readonly` under **Data Access**, then
use `/connect` to update Google access. The agenda shows open tasks due on the
selected day in a separate section.

On Linux, the example user timer prepares a briefing at 8:00 AM local time,
even when the TUI is closed. Keep your model and Google client settings in the
checkout's `.env` or set them in `~/.config/atlas/briefing.env`. The timer uses
the same saved connection and needs access to the unlocked OS keyring.

```sh
mkdir -p ~/.config/systemd/user
cp deploy/systemd/atlas-briefing.* ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now atlas-briefing.timer
systemctl --user start atlas-briefing.service
```

Run `/briefing` to read the latest result. Atlas stores only the latest scheduled
briefing in `~/.atlas/briefing.json` with owner-only file permissions and sends a
desktop notification without inbox or calendar details. Edit the timer's
`OnCalendar` setting to change the time. Run `systemctl --user status
atlas-briefing.service` to check a failed run.

## Google Contacts

Enable the **Google People API** in the Atlas Cloud project, add
`https://www.googleapis.com/auth/contacts.readonly` under **Data Access**, and
update access from `/connect`. Then ask Atlas a question like
“What’s Priya’s phone number?” Atlas looks up the named contact and shares the
match with your configured chat model. The answer is part of normal chat history.

## Image input

Use a vision-capable model. Drag an image onto the input field if your terminal
pastes the dropped file’s path, or enter `/image /path/to/screenshot.png`.
Paths can contain spaces. Then type your question and press Enter. Atlas
sends the image with that message and saves only the attachment name in the
transcript. Use `/detach` to remove the queued image before sending.
PNG, JPEG, and WebP images up to 10 MiB are supported.

## Sidebar

The sidebar shows the local time, date, and time zone. The configured
provider and model appear at the bottom. Ask Atlas for the weather when
you need a report.

See the [v1 release checklist](docs/v1-checklist.md).

Terminal commands require approval. Use the arrow keys and Enter to choose
**Approve** or **Cancel** in the chat, or click an option.
The model receives the output of approved commands.

Run Python examples with `uv run python` from the repository root. Use
`uv run --env-file .env` for examples that use your model endpoint. Omit `--env-file .env` if you exported the settings.

## Code review

Set `terminal.workspace` in `config.yaml` to the checkout you want Atlas to
inspect. Install `git` and `rg` (ripgrep) where the workspace tools run.
Then ask Atlas in chat, for example, “Where is Google sign-in handled?” or
“Review my staged and unstaged changes before I commit.”

Atlas asks before sharing each directory listing, file read, search result,
or Git inspection with your configured model. It can cite file paths and line
numbers. These review tools read the workspace without editing it, and `/review`
continues to open your personal briefing.

## Skills

Use `/skills` to list the skills shipped in the checkout, or run one with
`/skill <name> [request]`. For example, `/skill code-review Focus on Calendar`
loads the repository-review workflow. Natural-language requests such as
“Review my staged changes” also select it.

Each skill lives in its own `skills/<name>/SKILL.md` folder. Skills use the
existing tools and approvals. Try `/skill inbox-triage`,
`/skill calendar-agenda`, or `/skill meeting-prep Prepare me for my design sync`
with your existing Google connection. These workflows and `daily-planning`
keep the briefing out of saved chat history.

For agent development, try `/skill agent-eval Design tests for /connect`
or `/skill agent-observability Explain what to instrument in the model loop`.


### Browser skills

From the Atlas checkout, install Chromium and launch with browser support.

```sh
uv run --extra browser playwright install chromium
ATLAS_BROWSER_ENABLED=1 atlas
```

Use `/skill browser-automation Find and order …` to open a separate visible
Chromium window. Atlas shows browser actions for approval in the TUI. Before a
purchase, check the item and total in the approval. Use the browser directly
for sign-in and sensitive fields when Atlas hands off a step. The browser
closes at the end of the request, and browser turns stay out of saved chat
history.

Use `/skill web-extraction Extract the prices from https://…` for read-only
research on public pages.

## Tool examples

~~~python
from pathlib import Path
from tempfile import TemporaryDirectory

from atlas.tools.files import read_file, write_file
from atlas.tools.personal import PersonalStore
from atlas.tools.search import search_web
from atlas.tools.terminal import run_command
from atlas.tools.utilities import calculate, current_time
from atlas.tools.web import fetch_url
from atlas.tools.workspace import list_directory

with TemporaryDirectory() as directory:
    root = Path(directory)
    print(run_command(["pwd"], workspace=root))
    write_file("hello.txt", "Hello", workspace=root)
    print(read_file("hello.txt", workspace=root))
    print(list_directory(workspace=root))
    store = PersonalStore(root / "assistant.db")
    store.create_task("Try Atlas")
    print(store.list_tasks())

print(calculate("2 * (3 + 4)"), current_time())
print(search_web("Astral uv documentation"))
print(fetch_url("https://example.com")["title"])
~~~

For browser tools, run `uv sync --extra browser` and
`uv run --extra browser playwright install chromium`, then use
`browser_session(confirm)` from `atlas.tools.browser`. The callback receives
a human-readable action and returns whether you approved it.

## Agent integration

Load settings with `load_config()` from `atlas.config`. Example `config.yaml`:

~~~yaml
terminal:
  mode: sandbox
  workspace: ~/.local/share/atlas/workspace
~~~

Use a dedicated workspace containing only files you want commands to access.
Sandbox mode requires Linux with Bubblewrap available on PATH. Full mode
is explicit and runs commands with your account’s host permissions on Linux,
macOS, and Windows. Use an installed executable on Windows, such as
`["git", "--version"]`. Build the tool
list with `configured_tools(config, confirm)` and pass it to
`run_agent(model, question, tools)`. A confirmation callback should display
the action and return true only when you explicitly approve. An optional
`PersonalStore` and browser session register their respective tools.

Try a single request using the configured model.

~~~bash
uv run --env-file .env -- python -c '
from atlas.agent import run_agent
from atlas.config import load_config
from atlas.model import ChatModel
from atlas.tools.registry import configured_tools

def confirm(action):
    return input(f"{action} [y/N] ").strip().lower() == "y"

model = ChatModel.from_env()
tools = configured_tools(load_config(), confirm)
print(run_agent(model, "Use calculate to evaluate 2 * (3 + 4).", tools))
'
~~~

For an existing Git checkout, try `git_status(workspace=Path.cwd())`
or `git_diff("README.md", workspace=Path.cwd())` from
`atlas.tools.workspace`. These commands show short status and unstaged changes.
When using Atlas's sandbox, choose a workspace without credentials or other
private files you do not want terminal commands to read.

After installing the browser extra and Chromium:

~~~python
from atlas.tools.browser import browser_session

def confirm(action):
    return input(f"{action} [y/N] ").strip().lower() == "y"

with browser_session(confirm) as browser:
    print(browser.navigate("https://example.com"))
    print(browser.visible_text())
~~~

Atlas keeps one continuous conversation in `~/.atlas/history.sqlite3` and
restores messages posted since the last screen clear at startup. The model receives the latest 20 completed turns
along with a rolling summary of older turns. Atlas uses your configured model
to generate that summary.

Edit `src/atlas/SYSTEM.md` to customize Atlas’s system instructions. Atlas
reads the file for each turn and appends the current runtime details.

## Durable memory and conversation search

Atlas reads `~/.atlas/memories/USER.md` and `~/.atlas/memories/MEMORY.md`
on each chat turn. You can edit them directly. Atlas includes up to 2,000
characters per file in the context it sends to your model.

Ask Atlas directly, for example, **Remember that I prefer metric units**.
Atlas saves your preference or durable project fact through its Memory tool.

- `/memory` shows the files and IDs of entries saved from chat.
- `/forget <id>` removes a saved entry from its Markdown file. Earlier chat
  messages about it remain in conversation history.
- `/find <query>` shows exact excerpts from earlier messages, including
  messages hidden with `/clear`. Atlas can also use Conversation Search
  to answer requests about earlier messages.

The slash commands are handled locally and do not add turns to the saved chat.

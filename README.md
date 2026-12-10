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

Set these variables in a `.env` file at the root of the checkout.

```dotenv
AZURE_OPENAI_BASE_URL=
AZURE_OPENAI_API_KEY=
AZURE_OPENAI_DEPLOYMENT=
```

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

## Sidebar clock and weather

The clock uses your system time zone and updates every second. To enable
weather, add your latitude and longitude to `config.yaml` in the Atlas checkout.
These example coordinates are for Berlin.

```yaml
weather:
  latitude: 52.52
  longitude: 13.41
```

Restart Atlas after saving the file. Atlas fetches current conditions from
[Open-Meteo](https://open-meteo.com/en/docs) at startup and once every hour
while the TUI is open. If a refresh fails, the last successful reading is
marked stale.

See the [v1 release checklist](docs/v1-checklist.md).

Terminal commands require approval. Use the arrow keys and Enter to choose
**Approve** or **Cancel** in the chat, or click an option.
The model receives the output of approved commands.

Run Python examples with `uv run python` from the repository root. Use
`uv run --env-file .env` for examples that call your Azure deployment.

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

Try a one-shot Azure run:

~~~bash
uv run --env-file .env -- python -c '
import os
from atlas.agent import run_agent
from atlas.config import load_config
from atlas.model import ChatModel
from atlas.tools.registry import configured_tools

def confirm(action):
    return input(f"{action} [y/N] ").strip().lower() == "y"

model = ChatModel("azure", os.environ["AZURE_OPENAI_DEPLOYMENT"])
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

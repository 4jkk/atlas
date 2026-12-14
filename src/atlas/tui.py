import sys
import re
import sqlite3
from asyncio import Future as AsyncFuture, to_thread
from concurrent.futures import Future
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path
from time import monotonic

from pylatexenc.latex2text import LatexNodes2Text
from rich.cells import cell_len, split_graphemes
from rich.markdown import Markdown
from rich.segment import Segment
from rich.style import Style
from rich.text import Text
from textual import events, on, work
from textual.app import App, ComposeResult
from textual.color import Color
from textual.content import Content
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.geometry import Region
from textual.message import Message
from textual.selection import Selection
from textual.strip import Strip
from textual.style import Style as VisualStyle
from textual.visual import RenderOptions, RichVisual, Visual
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from atlas.agent import Tool, run_agent
from atlas.config import load_config
from atlas.briefing import GOOGLE_SKILLS, build_briefing, run_briefing_skill, run_scheduled, show_briefing
from atlas.calendar_review import run_calendar
from atlas.gmail import MailError, google_connection
from atlas.history import Conversation
from atlas.images import ImageAttachment, load_image, pasted_image_path
from atlas.memory import Memory
from atlas.model import ChatModel
from atlas.skills import REVIEW_REQUEST, Skill, load_skills
from atlas.tools.browser import browser_session
from atlas.tools.registry import browser_tools, configured_tools


MATH_OR_CODE = re.compile(
    r"(?P<code>```[\s\S]*?```|`[^`\n]*`)"
    r"|\\\[(?P<bracket>[\s\S]+?)\\\]"
    r"|\\\((?P<paren>.+?)\\\)"
    r"|(?<!\\)\$\$(?P<block>[\s\S]+?)\$\$"
    r"|(?<![\\$])\$(?![\s$])(?P<inline>[^\n$]+?)(?<!\s)\$(?![\d$])"
)
LATEX = LatexNodes2Text()


def format_answer(text: str) -> Markdown:
    def convert(match: re.Match) -> str:
        if match["code"]:
            return match[0]
        source = next(value for value in match.groups()[1:] if value is not None)
        try:
            result = LATEX.latex_to_text(source).strip()
        except ValueError:
            return match[0]
        if not result:
            return match[0]
        if match["bracket"] or match["block"]:
            return f"\n\n{result}\n\n"
        return result

    return Markdown(MATH_OR_CODE.sub(convert, text))


ATLAS_BANNER = r"""   ___  ________   ___   ____
  / _ |/_  __/ /  / _ | / __/
 / __ | / / / /__/ __ |_\ \
/_/ |_|/_/ /____/_/ |_/___/"""
MESSAGE_PLACEHOLDER = "Message Atlas"


class SelectableMarkdown(RichVisual):
    def __init__(self, widget: Static, markdown: Markdown) -> None:
        super().__init__(widget, markdown)
        self.rendered = Content("")

    def render_strips(
        self, width: int, height: int | None, style: VisualStyle, options: RenderOptions
    ) -> list[Strip]:
        # Textual's Content adds character offsets for mouse selection.
        text = Text()
        for index, line in enumerate(super().render_strips(width, None, style, options)):
            if index:
                text.append("\n")
            for segment in line:
                text.append(segment.text, segment.style)
        self.rendered = Content.from_rich_text(text)
        return self.rendered.render_strips(width, height, style, options)


class GradientBox(Static):
    def __init__(
        self, content: Text | Markdown, colors: tuple[Color, Color], *, classes: str
    ) -> None:
        super().__init__(content, classes=classes, markup=False)
        self.gradient = colors

    def render_lines(self, crop: Region) -> list[Strip]:
        strips = super().render_lines(crop)
        if self.text_selection is not None:
            return strips
        if self.region.height == 1 and strips:
            return [self.horizontal_gradient(strips[0], crop.x)]
        start, end = self.gradient
        height = max(1, self.region.height - 1)
        lines = []
        for y, strip in enumerate(strips, start=crop.y):
            color = start.blend(end, (y + 0.5) / (height + 1))
            background = Style(bgcolor=color.rich_color)
            lines.append(Strip(Segment.apply_style(strip, post_style=background), strip.cell_length))
        return lines

    def horizontal_gradient(self, strip: Strip, x: int) -> Strip:
        start, end = self.gradient
        width = max(1, self.region.width - 1)
        segments = []
        for segment in strip:
            graphemes, _ = split_graphemes(segment.text)
            for first, last, cells in graphemes:
                background = Style(bgcolor=start.blend(end, x / width).rich_color)
                segments.append(Segment(segment.text[first:last], (segment.style or Style()) + background))
                x += cells
        return Strip(segments, strip.cell_length)


class MessageBox(GradientBox):
    DEFAULT_CSS = """
    MessageBox { height: auto; padding: 1 2; color: #eeeeee; }
    """
    PROMPT_COLORS = (Color.parse("#343434"), Color.parse("#242424"))
    REPLY_COLORS = (Color.parse("#262626"), Color.parse("#151515"))

    def __init__(self, content: Text | Markdown, *, prompt: bool = False) -> None:
        colors = self.PROMPT_COLORS if prompt else self.REPLY_COLORS
        super().__init__(content, colors, classes="prompt" if prompt else "reply")

    def render(self) -> Visual:
        if isinstance(self.content, Markdown):
            return SelectableMarkdown(self, self.content)
        return super().render()

    def get_selection(self, selection: Selection) -> tuple[str, str] | None:
        visual = self._render()
        if isinstance(visual, SelectableMarkdown):
            return selection.extract(visual.rendered.plain), "\n"
        return super().get_selection(selection)


class ApprovalRequest(Vertical):
    BINDINGS = [("escape", "cancel", "Cancel")]
    DEFAULT_CSS = """
    ApprovalRequest { height: auto; margin-bottom: 1; padding: 1 2;
                      background: #151515; border-left: solid #666666; }
    ApprovalRequest OptionList { height: auto; padding: 0; border: none;
                                 background: #151515; }
    ApprovalRequest OptionList > .option-list--option { padding: 0; }
    ApprovalRequest OptionList > .option-list--option-highlighted {
        background: #333333; color: #ffffff; text-style: bold;
    }
    """

    def __init__(self, message: str, decision: Future[bool]) -> None:
        super().__init__()
        self.message = message
        self.decision = decision

    def compose(self) -> ComposeResult:
        yield Static(Text(self.message), classes="approval-message", markup=False)
        yield OptionList(
            Option(Text("→ Cancel"), id="cancel"),
            Option(Text("  Approve"), id="approve"),
            compact=True,
        )

    def on_mount(self) -> None:
        options = self.query_one(OptionList)
        options.highlighted = 0
        options.focus()

    @on(OptionList.OptionHighlighted)
    def mark_choice(self, event: OptionList.OptionHighlighted) -> None:
        for option_id, label in (("cancel", "Cancel"), ("approve", "Approve")):
            marker = "→ " if event.option_id == option_id else "  "
            event.option_list.replace_option_prompt(option_id, Text(marker + label))

    @on(OptionList.OptionSelected)
    def choose(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        self.resolve(event.option_id == "approve")

    def action_cancel(self) -> None:
        self.resolve(False)

    def resolve(self, approved: bool) -> None:
        if self.decision.done():
            return
        result = "Approved" if approved else "Cancelled"
        self.query_one(".approval-message", Static).update(Text(f"{self.message}\n{result}"))
        self.query_one(OptionList).display = False
        self.decision.set_result(approved)

    def on_unmount(self) -> None:
        if not self.decision.done():
            self.decision.set_result(False)


class ConnectionMenu(Vertical):
    BINDINGS = [("escape", "cancel", "Cancel")]
    DEFAULT_CSS = """
    ConnectionMenu { height: auto; margin-bottom: 1; padding: 1 2;
                     background: #151515; border-left: solid #666666; }
    ConnectionMenu OptionList { height: auto; background: #151515; }
    """

    def __init__(self, connected, label, choice):
        super().__init__()
        self.connected = connected
        self.label = label
        self.choice = choice

    def compose(self) -> ComposeResult:
        yield Static(Text("Connect an account"), markup=False)
        yield OptionList(
            Option(Text(self.label), id="google"),
            Option("Cancel", id="cancel"),
            compact=True,
        )

    def on_mount(self):
        self.query_one(OptionList).focus()

    @on(OptionList.OptionSelected)
    def select(self, event):
        event.stop()
        if event.option_id == "google":
            options = event.option_list
            options.clear_options()
            options.add_option(Option("Update Google access" if self.connected else "Sign in to Google", id="connect"))
            if self.connected:
                options.add_option(Option("Disconnect Google", id="disconnect"))
            options.add_option(Option("Cancel", id="cancel"))
            options.highlighted = 0
        elif not self.choice.done():
            self.choice.set_result(event.option_id)

    def action_cancel(self):
        if not self.choice.done():
            self.choice.set_result("cancel")

    def on_unmount(self):
        self.action_cancel()


CLOCK_DIGITS = {
    "0": ("█▀█", "█ █", "▀▀▀"),
    "1": (" ▀█", "  █", "  ▀"),
    "2": ("▀▀█", "█▀▀", "▀▀▀"),
    "3": ("▀▀█", " ▀█", "▀▀▀"),
    "4": ("█ █", "▀▀█", "  ▀"),
    "5": ("█▀▀", "▀▀█", "▀▀▀"),
    "6": ("█▀▀", "█▀█", "▀▀▀"),
    "7": ("▀▀█", "  █", "  ▀"),
    "8": ("█▀█", "█▀█", "▀▀▀"),
    "9": ("█▀█", "▀▀█", "▀▀▀"),
    ":": (" ", "▪", "▪"),
}


class DeploymentSidebar(Vertical):
    def __init__(self, provider: str, model: str) -> None:
        super().__init__(id="deployment")
        self.provider = provider
        self.model = model
        self.last_minute = None

    def compose(self) -> ComposeResult:
        yield Static(Text("ATLAS", style="bold"), id="banner", markup=False)
        with Vertical(id="sidebar-bottom"):
            with Vertical(id="clock-box"):
                yield Static(id="clock", markup=False)
                yield Static(id="clock-date", markup=False)
            yield Static(id="deployment-footer", markup=False)

    def on_mount(self) -> None:
        self.update_clock()
        self.set_interval(1, self.update_clock)

    def update_clock(self, *, force: bool = False) -> None:
        now = datetime.now().astimezone()
        minute = now.replace(second=0, microsecond=0)
        if not force and minute == self.last_minute:
            return
        self.last_minute = minute
        time_text = now.strftime("%H:%M")
        rows = [" ".join(CLOCK_DIGITS[digit][row] for digit in time_text) for row in range(3)]
        width = min(self.size.width, cell_len(self.provider) + 1 + cell_len(self.model))
        full = width - 2 >= max(map(cell_len, rows)) and self.size.height >= 12
        clock = "\n".join(rows) if full else time_text
        self.query_one("#clock", Static).update(Text(clock, no_wrap=True, overflow="crop"))
        self.query_one("#clock-date", Static).update(
            Text(now.strftime("%a %d %b · %Z"), no_wrap=True, overflow="ellipsis")
        )

    def on_resize(self, event: events.Resize) -> None:
        width = event.size.width
        artwork = ATLAS_BANNER if width >= max(map(len, ATLAS_BANNER.splitlines())) and event.size.height >= 8 else "ATLAS"
        self.query_one("#banner", Static).update(Text(artwork, style="bold", no_wrap=True, overflow="crop"))
        self.update_clock(force=True)
        footer_width = max(1, min(width, cell_len(self.provider) + 1 + cell_len(self.model)))
        self.query_one("#sidebar-bottom", Vertical).styles.width = footer_width
        width = footer_width
        provider = Text(self.provider, style="bold #80c7bf")
        model = Text(self.model, style="bold #d8c18d")
        if width < 3:
            model.truncate(width, overflow="ellipsis")
            footer = model
        else:
            provider_width = provider.cell_len
            if provider_width + 1 + model.cell_len > width:
                provider_width = min(provider_width, (width - 1) // 2)
            provider.truncate(provider_width, overflow="ellipsis")
            model.truncate(width - provider_width - 1, overflow="ellipsis")
            footer = Text(no_wrap=True, overflow="crop").append(provider).append(" ").append(model)
        self.query_one("#deployment-footer", Static).update(footer)


class ComposerInput(Input):
    class ImageDropped(Message):
        def __init__(self, path: Path) -> None:
            super().__init__()
            self.path = path

    def on_paste(self, event: events.Paste) -> None:
        if self.disabled:
            return
        path = pasted_image_path(event.text)
        if path is not None:
            event.prevent_default()
            event.stop()
            self.post_message(self.ImageDropped(path))


class AtlasApp(App, inherit_bindings=False):
    TITLE = "Atlas"
    CSS = """
    Screen { background: #050505; }
    #chat { width: 1fr; height: 1fr; align: center top; }
    #transcript, #composer { width: 100%; }
    #deployment { width: 34; max-width: 45%; height: 1fr; padding: 1;
                  background: #0b0b0b; border-left: solid #333333; }
    #banner { height: auto; color: #ededed; margin-bottom: 1; }
    #transcript { height: 1fr; padding: 0 2; }
    #transcript Static { height: auto; margin-bottom: 1; }
    #transcript .elapsed { color: #adadad; padding: 0 2; }
    #transcript .reply { margin-bottom: 0; }
    #transcript .prompt { padding: 0 2; }
    #composer { height: auto; padding: 0 2; }
    Input { background: #171717; border: tall #333333; }
    Input:focus { border: tall #787878; }
    #sidebar-bottom { dock: bottom; height: auto; }
    #clock-box { width: 100%; height: auto; border: solid #ffffff; }
    #clock { height: auto; color: #f3f3f3; text-style: bold; text-align: center; }
    #clock-date { height: 1; color: #adadad; text-align: center; }
    #deployment-footer { height: 1; width: 100%; }
    """

    def __init__(self, model, tools, conversation=None, *, config=None, memory=None) -> None:
        super().__init__()
        self.model = model
        self.skills = load_skills()
        self.tools = tools if config is None else [
            tool for tool in configured_tools(config, self.confirm_tool)
            if tool.name in {
                "search_web", "search_contacts", "current_time", "calculate", "run_command",
                "list_directory", "read_file", "search_workspace", "git_status", "git_diff",
            }
        ]
        self.conversation = conversation
        self.memory = memory
        if memory is not None:
            self.tools = [*self.tools, Tool(
                "save_memory",
                "Save a durable note when the user asks you to remember it. "
                "Use user for personal preferences or project for durable project facts.",
                {"target": {"type": "string", "enum": ["user", "project"]},
                 "text": {"type": "string"}},
                ("target", "text"), memory.remember,
            )]
        if conversation is not None:
            self.tools = [*self.tools, Tool(
                "search_conversation",
                "Find saved chat excerpts and paired replies by literal substring. "
                "Use a short distinctive phrase such as Cedar Archive, "
                "without quotes or added words. If it returns nothing, retry with fewer words.",
                {"query": {"type": "string"}}, ("query",), conversation.search,
            )]
        self.transcript = conversation.transcript_with_timing() if conversation else []
        self.started = None
        self.response = None
        self.pending = ""
        self.dirty = False
        self.reply_timer = None
        self.attached_image = None

    def compose(self) -> ComposeResult:
        with Horizontal():
            with Vertical(id="chat"):
                with VerticalScroll(id="transcript"):
                    for turn, elapsed in self.transcript:
                        yield MessageBox(Text(turn[0]["content"]), prompt=True)
                        yield MessageBox(format_answer(turn[-1]["content"]))
                        if elapsed is not None:
                            yield self.elapsed_label(elapsed)
                with Vertical(id="composer"):
                    yield ComposerInput(placeholder=MESSAGE_PLACEHOLDER, select_on_focus=False)
            yield DeploymentSidebar(self.model.provider_name, self.model.model)

    @staticmethod
    def elapsed_label(elapsed: float) -> Static:
        return Static(f"Elapsed {elapsed:.1f}s", classes="elapsed", markup=False)

    def on_mount(self) -> None:
        self.query_one(Input).focus()
        self.set_interval(0.1, self.refresh_turn)
        self.call_after_refresh(
            self.query_one("#transcript", VerticalScroll).anchor,
        )

    def on_click(self, event: events.Click) -> None:
        if event.button != 1:
            return
        if self.screen.selections:
            return
        entry = self.query_one(Input)
        if not entry.disabled and not entry.has_focus:
            entry.focus(scroll_visible=False)

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        message = event.value.strip()
        if not message or self.started is not None:
            return
        if message == "/quit":
            self.exit()
            return
        event.input.value = ""
        if message in {"/clear", "clear"}:
            await self.clear_transcript()
            return
        command = message.partition(" ")[0]
        if command == "/remember":
            self.notify("Unknown command. Ask Atlas in chat to remember something.")
            return
        if command in {"/memory", "/forget", "/find"}:
            await self.run_memory_command(command, message.partition(" ")[2].strip())
            return
        if command in {"/mail", "/calendar"}:
            await self.query_one("#transcript", VerticalScroll).mount(
                Static("Use /connect to manage Gmail and Calendar.", markup=False)
            )
            return
        if command in {"/review", "/today", "/tomorrow", "/briefing", "/connect"}:
            event.input.disabled = True
            self.run_google_command(command)
            return
        skill = None
        if command in {"/skills", "/skill"}:
            name, _, request = message.partition(" ")[2].strip().partition(" ")
            skill = self.skills.get(name) if command == "/skill" else None
            if skill is None:
                lines = ["Available skills:" if self.skills else "No skills found."]
                if command == "/skill" and name:
                    lines.insert(0, f"Unknown skill: {name}")
                lines.extend(f"/skill {item.name} — {item.description}" for item in self.skills.values())
                transcript = self.query_one("#transcript", VerticalScroll)
                await transcript.mount(Static(Text("\n".join(lines)), markup=False))
                transcript.scroll_end(animate=False, immediate=True)
                return
            message = request.strip() or skill.description
            if skill.name in GOOGLE_SKILLS:
                event.input.disabled = True
                self.run_google_command("/skill", skill=skill, request=message)
                return
        elif REVIEW_REQUEST.search(message):
            skill = self.skills.get("code-review")

        if message == "/detach":
            self.attached_image = None
            event.input.placeholder = MESSAGE_PLACEHOLDER
            return
        if command == "/image":
            await self.attach_image(message.partition(" ")[2].strip())
            return
        image = self.attached_image
        self.attached_image = None
        prompt = f"{message}\n[Image attached: {image.name}]" if image else message
        event.input.disabled = True
        event.input.placeholder = "Atlas is working…"
        transcript = self.query_one("#transcript", VerticalScroll)
        self.response = MessageBox(Text("Working…"))
        self.reply_timer = self.elapsed_label(0)
        transcript.mount(MessageBox(Text(prompt), prompt=True), self.response, self.reply_timer)
        transcript.anchor()
        self.started = monotonic()
        self.refresh_turn()
        self.ask_agent(message, self.started, image, skill)

    async def run_memory_command(self, command: str, argument: str) -> None:
        entry = self.query_one(Input)
        entry.disabled = True
        try:
            text = await to_thread(self.memory_command_result, command, argument)
        except (OSError, UnicodeError, ValueError, sqlite3.Error) as exc:
            text = str(exc)
        finally:
            entry.disabled = False
        transcript = self.query_one("#transcript", VerticalScroll)
        await transcript.mount(Static(Text(text), markup=False))
        transcript.anchor()
        entry.focus()

    def memory_command_result(self, command: str, argument: str) -> str:
        if command == "/find":
            if self.conversation is None:
                return "Conversation history is unavailable."
            matches = self.conversation.search(argument)
            return "\n\n".join(
                f"Turn {match['turn_id']} · {match['role']}\n{match['excerpt']}"
                + (f"\nReply: {match['reply_excerpt']}" if "reply_excerpt" in match else "")
                for match in matches
            ) or "No matching messages."
        if self.memory is None:
            return "Durable memory is unavailable."
        if command == "/memory":
            return self.memory.show()
        self.memory.forget(argument)
        return "Removed the memory entry."

    @work
    async def run_google_command(self, command: str, *, skill: Skill | None = None, request: str = "") -> None:
        entry = self.query_one(Input)
        transcript = self.query_one("#transcript", VerticalScroll)
        result = MessageBox(Text("Working…"))
        try:
            await transcript.mount(result)
            transcript.scroll_end(animate=False, immediate=True)
            try:
                if command == "/review":
                    message, _ = await to_thread(build_briefing, self.model)
                elif skill is not None:
                    message = await to_thread(run_briefing_skill, self.model, skill, request)
                elif command == "/briefing":
                    message = await to_thread(show_briefing)
                elif command in {"/today", "/tomorrow"}:
                    message = await to_thread(run_calendar, tomorrow=command == "/tomorrow")
                else:
                    await result.remove()
                    message = await self.manage_connections(transcript)
                    if message:
                        await transcript.mount(MessageBox(Text(message)))
                        transcript.scroll_end(animate=False, immediate=True)
                    return
                result.update(format_answer(message))
            except MailError as exc:
                if not result.is_attached:
                    await transcript.mount(result)
                result.update(Text(str(exc)))
            except Exception:
                if not result.is_attached:
                    await transcript.mount(result)
                result.update(Text("Google setup or review failed. Check your configuration and retry."))
        finally:
            entry.disabled = False
            entry.focus()

    async def manage_connections(self, transcript: VerticalScroll) -> str:
        try:
            connected, label = await to_thread(google_connection, "status")
        except MailError:
            connected, label = False, "Google · Not configured"
        choice = AsyncFuture()
        menu = ConnectionMenu(connected, label, choice)
        await transcript.mount(menu)
        transcript.scroll_end(animate=False, immediate=True)
        action = await choice
        await menu.remove()
        if action == "cancel":
            return ""
        progress = MessageBox(Text("Opening Google sign-in…" if action == "connect" else "Disconnecting…"))
        await transcript.mount(progress)
        transcript.scroll_end(animate=False, immediate=True)
        try:
            return await to_thread(google_connection, action)
        finally:
            await progress.remove()

    @on(ComposerInput.ImageDropped)
    async def on_image_dropped(self, event: ComposerInput.ImageDropped) -> None:
        if self.started is None:
            await self.attach_image(str(event.path))

    async def attach_image(self, name: str) -> None:
        transcript = self.query_one("#transcript", VerticalScroll)
        try:
            if not name:
                raise ValueError("Usage: /image <path>")
            self.attached_image = await to_thread(load_image, Path(name))
        except (OSError, ValueError, RuntimeError) as exc:
            await transcript.mount(Static(Text(str(exc)), markup=False))
            transcript.scroll_end(animate=False, immediate=True)
            return
        self.query_one(Input).placeholder = f"Image attached: {self.attached_image.name}"


    def confirm_tool(self, action: str) -> bool:
        decision: Future[bool] = Future()
        self.call_from_thread(self.show_approval, action, decision)
        return decision.result()

    async def show_approval(self, action: str, decision: Future[bool]) -> None:
        transcript = self.query_one("#transcript", VerticalScroll)
        await transcript.mount(ApprovalRequest(action, decision), before=self.response)
        transcript.scroll_end(animate=False, immediate=True)

    async def clear_transcript(self) -> None:
        transcript = self.query_one("#transcript", VerticalScroll)
        warning = None
        if self.conversation:
            try:
                self.conversation.clear_visible_transcript()
            except sqlite3.Error as exc:
                warning = f"Could not save the cleared view: {exc}"
        self.transcript.clear()
        self.response = None
        self.reply_timer = None
        self.attached_image = None
        self.screen.clear_selection()
        await transcript.remove_children()
        if warning:
            await transcript.mount(Static(Text(warning), markup=False))
        transcript.scroll_home(animate=False, immediate=True)
        entry = self.query_one(Input)
        entry.placeholder = MESSAGE_PLACEHOLDER
        entry.focus()

    @work(thread=True)
    def ask_agent(self, message: str, started: float, image: ImageAttachment | None, skill: Skill | None = None) -> None:
        warning = None
        turn = []
        browser_skill = skill is not None and skill.name in {"browser-automation", "web-extraction"}
        try:
            previous_revision, history, summary = 0, (), ""
            if self.conversation and not browser_skill:
                previous_revision, history, summary, warning = self.conversation.context(self.model)
            memory, memory_warnings = self.memory.context() if self.memory else ({}, [])
            if memory_warnings:
                warning = " ".join(filter(None, (warning, *memory_warnings)))
            session = browser_session(self.confirm_tool, headed=True) if browser_skill else nullcontext()
            with session as browser:
                tools = (
                    browser_tools(browser, read_only=skill.name == "web-extraction")
                    if browser_skill else self.tools
                )
                answer = run_agent(
                    self.model, message, tools,
                    history=history, summary=summary, completed_turn=None if browser_skill else turn,
                    persistent_history=self.conversation is not None and not browser_skill,
                    image=image, skill=skill, memory=memory, tool_round_limit=20 if browser_skill else 6,
                    on_text=lambda text: self.call_from_thread(self.receive_text, text),
                    on_tool_round=lambda: self.call_from_thread(self.receive_text, None),
                )
        except Exception as exc:
            error = (
                "Could not analyze the image. Check that your configured model accepts image input."
                if image else f"Error: {exc}"
            )
            self.call_from_thread(self.finish_turn, error, False, monotonic() - started)
        else:
            elapsed = monotonic() - started
            if self.conversation and not browser_skill:
                try:
                    self.conversation.append(previous_revision, turn, elapsed=elapsed)
                except (OSError, sqlite3.Error, RuntimeError) as exc:
                    warning = f"Turn could not be saved: {exc}"
            self.call_from_thread(self.finish_turn, answer, True, elapsed, warning)

    def receive_text(self, text: str | None) -> None:
        self.pending = self.pending + text if text is not None else ""
        self.dirty = True

    def refresh_turn(self) -> None:
        if self.started is None:
            return
        self.reply_timer.update(f"Elapsed {monotonic() - self.started:.1f}s")
        if self.dirty:
            self.response.update(Text(self.pending or "Working…"))
            self.dirty = False

    def finish_turn(self, text: str, success: bool, elapsed: float, warning: str | None = None) -> None:
        self.started = None
        self.pending = ""
        self.dirty = False
        self.response.update(format_answer(text) if success else Text(text))
        transcript = self.query_one("#transcript", VerticalScroll)
        if warning:
            transcript.mount(Static(Text(warning), markup=False))
        self.reply_timer.update(f"Elapsed {elapsed:.1f}s")
        message_input = self.query_one(Input)
        message_input.placeholder = MESSAGE_PLACEHOLDER
        message_input.disabled = False
        message_input.focus()


def main() -> None:
    try:
        model = ChatModel.from_env()
        if sys.argv[1:] == ["--run-briefing"]:
            raise SystemExit(0 if run_scheduled(model) else 1)
        config = load_config()
        conversation = Conversation(Path.home() / ".atlas" / "history.sqlite3")
        memory = Memory(conversation.path.parent / "memories")
        app = AtlasApp(model, [], conversation, config=config, memory=memory)
    except (OSError, ValueError, sqlite3.Error) as exc:
        raise SystemExit(f"Atlas: {exc}") from exc

    app.run()

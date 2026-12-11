from functools import partial
from pathlib import Path

from atlas.agent import Tool
from atlas.tools import contacts, files, search, terminal, utilities, web, workspace


def configured_tools(config, confirm, *, personal=None, browser=None):
    root = config.workspace
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    string = {"type": "string"}
    integer = {"type": "integer"}

    def gated(label, handler):
        def invoke(**args):
            if not confirm(f"{label}: {args!r}"):
                return {"status": "declined"}
            return handler(**args)
        return invoke

    def local_search(query):
        if not confirm(f"Search home filenames for {query!r} and share matching paths with the model?"):
            return {"status": "declined"}
        return search.search_filenames(query, Path.home())

    def local_result(label, handler):
        return gated(f"{label} and share the result with the model", handler)

    tools = [
        Tool("search_contacts", "Look up a named person’s phone numbers in the user's connected Google Contacts. "
             "Use for explicit user requests for a contact's number, never for bulk searches.",
             {"name": string}, ("name",), contacts.search_phone_numbers),
        Tool("search_web", "Find public web pages.", {"query": string}, ("query",), search.search_web),
        Tool("search_local", "Find filenames in the home folder.", {"query": string}, ("query",), local_search),
        Tool("fetch_url", "Read text from a public URL.", {"url": string}, ("url",), web.fetch_url),
        Tool("current_time", "Get the time in an IANA timezone.", {"timezone": string}, (), utilities.current_time),
        Tool("calculate", "Evaluate arithmetic.", {"expression": string}, ("expression",), utilities.calculate),
        Tool("read_file", "Read a workspace file. Provide a range to get numbered lines.",
             {"path": string, "start_line": integer, "end_line": integer}, ("path",),
             local_result("Read file", partial(files.read_file, workspace=root))),
        Tool("write_file", "Write a workspace file.", {"path": string, "text": string, "overwrite": {"type": "boolean"}},
             ("path", "text"), gated("Write file", partial(files.write_file, workspace=root))),
        Tool("search_workspace", "Find literal text in the workspace and report paths and line numbers.",
             {"query": string, "path": string}, ("query",),
             local_result("Search workspace", partial(workspace.search_workspace, workspace=root, mode=config.mode))),
        Tool("list_directory", "List workspace entries.", {"path": string}, (),
             local_result("List directory", partial(workspace.list_directory, workspace=root))),
        Tool("git_status", "List changes in the workspace Git repository.", {}, (),
             local_result("Read Git status", partial(workspace.git_status, workspace=root, mode=config.mode))),
        Tool("git_diff", "Show unstaged Git changes, or staged changes if staged is true.",
             {"path": string, "staged": {"type": "boolean"}}, (),
             local_result("Read Git diff", partial(workspace.git_diff, workspace=root, mode=config.mode))),
        Tool("run_command", "Run a terminal command.", {"argv": {"type": "array", "items": string}}, ("argv",),
             local_result(f"Run command in {root} ({config.mode})",
                          partial(terminal.run_command, workspace=root, mode=config.mode))),
    ]
    if personal is not None:
        for name, args in (
            ("create_note", {"text": string}), ("list_notes", {}),
            ("delete_note", {"id": integer}), ("create_task", {"text": string}),
            ("list_tasks", {}), ("complete_task", {"id": integer}),
        ):
            label = name.replace("_", " ")
            tools.append(Tool(name, label.capitalize(), args, tuple(args),
                              gated(label, getattr(personal, name))))
    if browser is not None:
        tools.extend(browser_tools(browser))
        tools.append(Tool("browser_visible_text", "Read visible browser text.", {}, (), browser.visible_text))
    return tools


def browser_tools(browser, *, read_only=False):
    string = {"type": "string"}
    tools = [
        Tool("browser_navigate", "Open a public URL in the browser.", {"url": string}, ("url",), browser.navigate),
        Tool("browser_inspect", "Read the current page and get selectors for visible controls.",
             {}, (), browser.inspect_page),
    ]
    if not read_only:
        tools.extend([
            Tool("browser_click", "Click a visible control. Explain the action and its consequences to the user.",
                 {"selector": string, "purpose": string}, ("selector",), browser.click),
            Tool("browser_fill", "Enter non-sensitive text into a visible form field.",
                 {"selector": string, "text": string}, ("selector", "text"), browser.fill),
            Tool("browser_handoff", "Wait while the user completes a step in the open browser window.",
                 {"instructions": string}, ("instructions",), browser.handoff),
        ])
    return tools

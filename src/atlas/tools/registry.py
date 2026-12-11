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
        Tool("read_file", "Read a workspace file.", {"path": string}, ("path",),
             local_result("Read file", partial(files.read_file, workspace=root))),
        Tool("write_file", "Write a workspace file.", {"path": string, "text": string, "overwrite": {"type": "boolean"}},
             ("path", "text"), gated("Write file", partial(files.write_file, workspace=root))),
        Tool("list_directory", "List workspace entries.", {"path": string}, (),
             local_result("List directory", partial(workspace.list_directory, workspace=root))),
        Tool("git_status", "List changes in the workspace Git repository.", {}, (),
             local_result("Read Git status", partial(workspace.git_status, workspace=root, mode=config.mode))),
        Tool("git_diff", "Show unstaged Git changes.", {"path": string}, (),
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
        for name, args in (
            ("navigate", {"url": string}), ("visible_text", {}),
            ("click", {"selector": string}), ("fill", {"selector": string, "text": string}),
        ):
            tools.append(Tool(f"browser_{name}", name.replace("_", " ").capitalize(),
                              args, tuple(args), getattr(browser, name)))
    return tools

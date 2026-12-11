from pathlib import Path

from atlas.tools.files import workspace_path
from atlas.tools.terminal import run_command


def list_directory(path=".", *, workspace):
    directory = workspace_path(workspace, path)
    return sorted(entry.name for entry in directory.iterdir())[:200]


def git_status(*, workspace, mode="sandbox"):
    return run_command(
        ["git", "--no-optional-locks", "--no-pager", "status", "--short"],
        workspace=workspace, mode=mode,
    )


def git_diff(path=None, *, workspace, mode="sandbox", staged=False):
    argv = ["git", "--no-pager", "--literal-pathspecs", "diff", "--no-ext-diff", "--no-textconv"]
    if staged:
        argv.append("--cached")
    if path is not None:
        target = workspace_path(workspace, path)
        argv.extend(["--", str(target.relative_to(Path(workspace).resolve()))])
    return run_command(argv, workspace=workspace, mode=mode)


def search_workspace(query, path=".", *, workspace, mode="sandbox"):
    if not query.strip() or len(query) > 512 or any(char in query for char in "\r\n\x00"):
        raise ValueError("Search for one nonempty line of up to 512 characters.")
    root = Path(workspace).resolve()
    target = workspace_path(root, path)
    relative = str(target.relative_to(root))
    result = run_command(
        ["rg", "--no-config", "--fixed-strings", "--line-number", "--with-filename",
         "--color", "never", "--max-count", "30", "--max-columns", "500",
         "--", query, relative],
        workspace=root, mode=mode,
    )
    return result

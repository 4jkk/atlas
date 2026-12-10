from pathlib import Path

from atlas.tools.files import workspace_path
from atlas.tools.terminal import run_command


def list_directory(path=".", *, workspace):
    directory = workspace_path(workspace, path)
    return sorted(entry.name for entry in directory.iterdir())[:200]


def git_status(*, workspace, mode="sandbox"):
    return run_command(
        ["git", "--no-pager", "status", "--short"],
        workspace=workspace, mode=mode,
    )


def git_diff(path=None, *, workspace, mode="sandbox"):
    argv = ["git", "--no-pager", "--literal-pathspecs", "diff", "--no-ext-diff", "--no-textconv"]
    if path is not None:
        target = workspace_path(workspace, path)
        argv.extend(["--", str(target.relative_to(Path(workspace).resolve()))])
    return run_command(argv, workspace=workspace, mode=mode)

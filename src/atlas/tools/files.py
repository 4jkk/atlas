from pathlib import Path

MAX_BYTES = 65536


def workspace_path(workspace, path):
    root = Path(workspace).resolve(strict=True)
    relative = Path(path)
    if relative.is_absolute():
        raise ValueError("Use a workspace-relative path.")
    target = (root / relative).resolve()
    if not target.is_relative_to(root):
        raise ValueError("Path escapes the workspace.")
    return target


def read_file(path, *, workspace):
    target = workspace_path(workspace, path)
    if not target.is_file():
        raise ValueError("Expected a regular file.")
    with target.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("File exceeds the read limit.")
    return data.decode("utf-8")


def write_file(path, text, *, workspace, overwrite=False):
    target = workspace_path(workspace, path)
    if target.exists() and not target.is_file():
        raise ValueError("Expected a regular file.")
    data = text.encode("utf-8")
    if len(data) > MAX_BYTES:
        raise ValueError("Text exceeds the write limit.")
    with target.open("wb" if overwrite else "xb") as stream:
        return stream.write(data)

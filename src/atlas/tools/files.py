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


def read_file(path, *, workspace, start_line=None, end_line=None):
    target = workspace_path(workspace, path)
    if not target.is_file():
        raise ValueError("Expected a regular file.")
    with target.open("rb") as stream:
        if start_line is not None or end_line is not None:
            first = 1 if start_line is None else start_line
            last = first + 199 if end_line is None else end_line
            if not 1 <= first <= last or last - first >= 200:
                raise ValueError("Choose a positive line range of at most 200 lines.")
            lines = []
            size = 0
            for number in range(1, last + 1):
                line = stream.readline(MAX_BYTES + 1)
                if not line:
                    break
                if len(line) > MAX_BYTES:
                    raise ValueError("File contains a line that exceeds the read limit.")
                if number >= first:
                    size += len(line)
                    if size > MAX_BYTES:
                        raise ValueError("Selected lines exceed the read limit.")
                    text = line.decode("utf-8").rstrip("\r\n")
                    lines.append(f"{number}: {text}")
            return "\n".join(lines)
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

"""User-editable durable notes with explicit, atomic updates."""

import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

MEMORY_LIMIT = 2000
MEMORY_FILES = {"user": "USER.md", "project": "MEMORY.md"}
SAVED_ENTRY = re.compile(r"^- (.+) <!-- atlas:([0-9a-f]{32}) -->$")


class Memory:
    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def context(self):
        notes, warnings = {}, []
        for target, filename in MEMORY_FILES.items():
            try:
                with (self.directory / filename).open(encoding="utf-8") as stream:
                    text = stream.read(MEMORY_LIMIT + 1)
            except FileNotFoundError:
                continue
            except (OSError, UnicodeError) as exc:
                warnings.append(f"Could not read {filename}: {exc}")
                continue
            if len(text) > MEMORY_LIMIT:
                warnings.append(f"{filename} exceeds {MEMORY_LIMIT} characters. Context was truncated.")
            text = re.sub(r" <!-- atlas:[0-9a-f]{32} -->", "", text[:MEMORY_LIMIT]).strip()
            if text:
                notes[target] = text
        return notes, warnings

    def remember(self, target: str, text: str) -> str:
        if target not in MEMORY_FILES:
            raise ValueError("Memory target must be user or project.")
        text = text.strip()
        if not text or len(text) > MEMORY_LIMIT or text.splitlines() != [text]:
            raise ValueError(f"Enter one line of up to {MEMORY_LIMIT} characters.")
        path = self.directory / MEMORY_FILES[target]
        original = self._read(path)
        for line in original.splitlines():
            entry = SAVED_ENTRY.fullmatch(line)
            if entry and entry[1] == text:
                return entry[2]
        identifier = uuid4().hex
        separator = "\n" if original and not original.endswith("\n") else ""
        self._write(path, f"{original}{separator}- {text} <!-- atlas:{identifier} -->\n")
        return identifier

    def show(self) -> str:
        sections = []
        for filename in MEMORY_FILES.values():
            content = self._read(self.directory / filename)
            lines = []
            for line in content.splitlines():
                match = SAVED_ENTRY.fullmatch(line)
                lines.append(f"{match[2]}  {match[1]}" if match else line)
            sections.append(f"{filename}\n" + ("\n".join(lines) or "(empty)"))
        return "\n\n".join(sections)

    def forget(self, identifier: str) -> None:
        for filename in MEMORY_FILES.values():
            path = self.directory / filename
            lines = self._read(path).splitlines(keepends=True)
            for index, line in enumerate(lines):
                match = SAVED_ENTRY.fullmatch(line.rstrip("\r\n"))
                if match and match[2] == identifier:
                    del lines[index]
                    self._write(path, "".join(lines))
                    return
        raise ValueError("Memory ID not found. Use /memory to see saved IDs.")

    @staticmethod
    def _read(path: Path) -> str:
        try:
            with path.open(encoding="utf-8", newline="") as stream:
                return stream.read()
        except FileNotFoundError:
            return ""

    def _write(self, path: Path, text: str) -> None:
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with NamedTemporaryFile(
            dir=self.directory, mode="w", encoding="utf-8", newline="", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            try:
                stream.write(text)
                stream.close()
                os.replace(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)

from base64 import b64encode
from dataclasses import dataclass
from pathlib import Path
from shlex import split
from urllib.parse import unquote, urlsplit


MAX_IMAGE_BYTES = 10 * 1024 * 1024


@dataclass(frozen=True)
class ImageAttachment:
    name: str
    url: str


def load_image(path: Path) -> ImageAttachment:
    path = path.expanduser()
    if not path.is_file():
        raise ValueError("Choose a local image file.")
    with path.open("rb") as image:
        data = image.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Choose an image up to 10 MiB.")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        mime = "image/webp"
    else:
        raise ValueError("Choose a PNG, JPEG, or WebP image.")
    return ImageAttachment(path.name, f"data:{mime};base64,{b64encode(data).decode('ascii')}")


def pasted_image_path(text: str) -> Path | None:
    value = text.strip()
    if not value or len(value.splitlines()) != 1:
        return None
    candidates = [value]
    try:
        words = split(value)
    except ValueError:
        words = []
    if len(words) == 1:
        candidates.append(words[0])
    for candidate in candidates:
        if candidate.startswith("file:"):
            try:
                uri = urlsplit(candidate)
            except ValueError:
                continue
            if uri.netloc not in ("", "localhost"):
                continue
            candidate = unquote(uri.path)
        try:
            path = Path(candidate).expanduser()
            if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} and path.is_file():
                return path
        except (OSError, RuntimeError, ValueError):
            continue
    return None

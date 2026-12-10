from pathlib import Path
from ddgs import DDGS

def search_filenames(
    query: str,
    root: Path,
    limit: int = 10,
) -> list[str]:

    phrase = query.strip().casefold()
    if not phrase or limit < 1:
        return []

    matches: list[str] = []
    directories = [root]

    while directories:
        directory = directories.pop()

        try:
            entries = sorted(directory.iterdir())
        except OSError:
            continue

        for path in entries:
            if path.name.startswith(".") or path.is_symlink():
                continue
            if path.is_dir():
                directories.append(path)
            elif path.is_file() and phrase in path.name.casefold():
                matches.append(str(path.relative_to(root)))
                if len(matches) >= limit:
                    return matches
    return matches

def search_web(query: str) -> list[dict[str, str]]:
    """Return up to five bing results with titles, URLs, and snippets."""
    query = query.strip()
    if not query:
        return []

    results = DDGS(timeout=10).text(
        query,
        backend="bing",
        max_results=5,
    )

    return [
        {
            "title": result["title"],
            "url": result["href"],
            "snippet": result["body"],
        }
        for result in results
    ]

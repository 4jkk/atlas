"""Build an Atlas wheel from a committed source tree and a desktop OAuth client."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
from zipfile import ZipFile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-file", required=True, type=Path)
    parser.add_argument("--out-dir", type=Path, default=Path("dist"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        installed = json.loads(args.client_file.read_text())["installed"]
        client_id = installed["client_id"]
        secret = installed["client_secret"]
        if not client_id.endswith(".apps.googleusercontent.com") or not isinstance(secret, str) or not secret.strip():
            raise ValueError
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        parser.error("Provide a valid Google desktop OAuth client JSON.")
    out = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="atlas-release-") as directory:
        staging = Path(directory) / "source"
        archive = Path(directory) / "source.tar"
        with archive.open("wb") as stream:
            subprocess.run(["git", "archive", "HEAD"], cwd=root, stdout=stream, check=True)
        staging.mkdir()
        with tarfile.open(archive) as source:
            source.extractall(staging, filter="data")
        target = staging / "src/atlas/gmail-client.json"
        if target.exists():
            raise SystemExit("Remove the OAuth client from tracked source before building.")
        target.write_text(json.dumps({"installed": {
            "client_id": client_id, "client_secret": secret,
        }}))
        wheels = Path(directory) / "wheels"
        subprocess.run(["uv", "build", "--wheel", "--out-dir", str(wheels), str(staging)], check=True)
        wheel, = wheels.glob("*.whl")
        with ZipFile(wheel) as package:
            if json.loads(package.read("atlas/gmail-client.json"))["installed"]["client_id"] != client_id:
                raise SystemExit("OAuth configuration missing from release.")
        destination = out / wheel.name
        if destination.exists():
            raise SystemExit(f"Release artifact already exists: {destination}")
        shutil.copyfile(wheel, destination)
        print(f"Built {destination}")


if __name__ == "__main__":
    main()

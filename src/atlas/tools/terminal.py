import os
import selectors
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

OUTPUT_LIMIT = 32768


def run_command(argv, *, workspace, mode="sandbox", timeout=15):
    """Run an argument vector and capture bounded output."""
    if not isinstance(argv, list) or not argv or any(
        not isinstance(arg, str) or "\0" in arg for arg in argv
    ) or not argv[0]:
        raise ValueError("Expected a nonempty list of command arguments.")
    if not 0 < timeout <= 300:
        raise ValueError("Timeout must be between 0 and 300 seconds.")
    root = Path(workspace).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Workspace must be a directory.")

    if mode == "sandbox":
        bubblewrap = shutil.which("bwrap") if sys.platform.startswith("linux") else None
        if bubblewrap is None:
            raise RuntimeError(
                "Sandbox mode requires Linux and Bubblewrap on PATH. "
                "Install Bubblewrap on Linux or explicitly select full mode."
            )
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8"}
        command = [bubblewrap, "--unshare-all", "--die-with-parent"]
        for path in ("/usr", "/bin", "/sbin", "/lib", "/lib64"):
            if Path(path).exists():
                command.extend(["--ro-bind", path, path])
        command.extend([
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
            "--dir", "/home/atlas", "--setenv", "HOME", "/home/atlas",
            "--bind", str(root), "/workspace", "--chdir", "/workspace", "--",
        ])
        command.extend(argv)
    elif mode == "full":
        command = argv
        inherited = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR")
        if os.name == "nt":
            inherited += ("SystemRoot", "WINDIR", "PATHEXT", "TEMP", "TMP", "USERPROFILE")
        env = {name: os.environ[name] for name in inherited if name in os.environ}
        env.setdefault("PATH", os.defpath)
        if os.name == "nt":
            executable = shutil.which(argv[0])
            if executable is None:
                raise RuntimeError(f"Command not found: {argv[0]}")
            if Path(executable).suffix.lower() in {".bat", ".cmd"}:
                raise ValueError("Use an executable instead of a Windows batch file.")
            return _run_windows([executable, *argv[1:]], root, env, timeout)
    else:
        raise ValueError(f"Unknown terminal mode: {mode}")

    try:
        process = subprocess.Popen(
            command, cwd=root, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
        )
    except OSError as exc:
        raise RuntimeError(f"Could not start {mode} command: {exc}") from exc

    output = {"stdout": bytearray(), "stderr": bytearray()}
    deadline = time.monotonic() + timeout
    truncated = timed_out = False
    with process, selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ, "stdout")
        selector.register(process.stderr, selectors.EVENT_READ, "stderr")
        try:
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(command, timeout)
                for key, _ in selector.select(remaining):
                    chunk = os.read(key.fd, 8192)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    buffer = output[key.data]
                    available = OUTPUT_LIMIT - len(buffer)
                    truncated |= len(chunk) > available
                    buffer.extend(chunk[:available])
            process.wait(timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            if timed_out or process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()

    return {
        "exit_code": process.returncode,
        **{name: value.decode("utf-8", "replace") for name, value in output.items()},
        "timed_out": timed_out,
        "truncated": truncated,
    }


def _run_windows(command, root, env, timeout):
    # Windows selectors cannot watch subprocess pipes. Drain each in a thread.
    try:
        process = subprocess.Popen(
            command, cwd=root, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
        )
    except OSError as exc:
        raise RuntimeError(f"Could not start full command: {exc}") from exc

    output = {"stdout": bytearray(), "stderr": bytearray()}
    truncated = threading.Event()

    def drain(stream, buffer):
        with stream:
            while chunk := stream.read(8192):
                available = OUTPUT_LIMIT - len(buffer)
                if len(chunk) > available:
                    truncated.set()
                buffer.extend(chunk[:available])

    readers = [
        threading.Thread(target=drain, args=(getattr(process, name), buffer), daemon=True)
        for name, buffer in output.items()
    ]
    deadline = time.monotonic() + timeout
    timed_out = False
    try:
        for reader in readers:
            reader.start()
        process.wait(timeout=max(0, deadline - time.monotonic()))
        for reader in readers:
            reader.join(timeout=max(0, deadline - time.monotonic()))
        timed_out = any(reader.is_alive() for reader in readers)
    except subprocess.TimeoutExpired:
        timed_out = True
    finally:
        if process.poll() is None:
            system_root = env.get("SystemRoot")
            if system_root:
                try:
                    subprocess.run(
                        [str(Path(system_root) / "System32" / "taskkill.exe"),
                         "/PID", str(process.pid), "/T", "/F"],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, timeout=2, env=env, check=False,
                    )
                except (OSError, subprocess.TimeoutExpired):
                    pass
            process.kill()
            process.wait()

    return {
        "exit_code": process.returncode,
        **{name: bytes(value).decode("utf-8", "replace") for name, value in output.items()},
        "timed_out": timed_out,
        "truncated": truncated.is_set(),
    }

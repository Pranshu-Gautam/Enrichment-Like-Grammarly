from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"


def venv_python() -> Path:
    if WINDOWS:
        return ROOT / ".venv" / "Scripts" / "python.exe"
    return ROOT / ".venv" / "bin" / "python"


def npm_executable() -> str:
    return "npm.cmd" if WINDOWS else "npm"


def ensure_env_file() -> None:
    env_path = ROOT / ".env"
    example_path = ROOT / ".env.example"
    if not env_path.exists() and example_path.exists():
        shutil.copyfile(example_path, env_path)
        print("[setup] Created .env from .env.example")


def validate_environment() -> list[str]:
    errors: list[str] = []
    python_path = venv_python()
    npm_install = f"{npm_executable()} install"
    if not python_path.exists():
        errors.append(f"Missing virtualenv Python at {python_path}")
    if shutil.which(npm_executable()) is None:
        errors.append(f"Could not find {npm_executable()} on PATH")
    if not (ROOT / "web" / "node_modules").exists():
        errors.append(f"Missing web/node_modules. Run `cd web && {npm_install}` first.")
    if not (ROOT / "extension" / "node_modules").exists():
        errors.append(f"Missing extension/node_modules. Run `cd extension && {npm_install}` first.")
    return errors


class ManagedProcess:
    def __init__(self, name: str, command: list[str], cwd: Path) -> None:
        self.name = name
        self.command = command
        self.cwd = cwd
        self.process: subprocess.Popen[str] | None = None
        self._reader: threading.Thread | None = None

    def start(self) -> None:
        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP if WINDOWS else 0
        self.process = subprocess.Popen(
            self.command,
            cwd=self.cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            creationflags=creationflags,
        )
        self._reader = threading.Thread(target=self._stream_output, daemon=True)
        self._reader.start()

    def _stream_output(self) -> None:
        assert self.process is not None
        assert self.process.stdout is not None
        for line in self.process.stdout:
            print(f"[{self.name}] {line}", end="")

    def poll(self) -> int | None:
        if self.process is None:
            return None
        return self.process.poll()

    def stop(self) -> None:
        if self.process is None or self.process.poll() is not None:
            return
        try:
            if WINDOWS:
                self.process.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                self.process.terminate()
        except OSError:
            return
        deadline = time.time() + 5
        while time.time() < deadline:
            if self.process.poll() is not None:
                return
            time.sleep(0.2)
        self.process.kill()


def build_processes(skip_extension: bool) -> list[ManagedProcess]:
    processes = [
        ManagedProcess(
            "api",
            [str(venv_python()), "-m", "uvicorn", "app.main:app", "--reload", "--app-dir", "backend"],
            ROOT,
        ),
        ManagedProcess("web", [npm_executable(), "run", "dev"], ROOT / "web"),
    ]
    if not skip_extension:
        processes.append(ManagedProcess("extension", [npm_executable(), "run", "build:watch"], ROOT / "extension"))
    return processes


def run(skip_extension: bool) -> int:
    ensure_env_file()
    errors = validate_environment()
    if errors:
        for error in errors:
            print(f"[error] {error}")
        return 1

    processes = build_processes(skip_extension)
    print("[setup] Starting development stack")
    print("[setup] Web: http://localhost:3000")
    print("[setup] API: http://127.0.0.1:8000")
    print("[setup] Press Ctrl+C once to stop everything")

    for process in processes:
        process.start()

    try:
        while True:
            for process in processes:
                exit_code = process.poll()
                if exit_code is not None:
                    print(f"[error] {process.name} exited with code {exit_code}")
                    return exit_code or 0
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[setup] Stopping development stack")
        return 0
    finally:
        for process in reversed(processes):
            process.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the API, web app, and extension build watcher in one console.")
    parser.add_argument("--check", action="store_true", help="Validate prerequisites without starting processes.")
    parser.add_argument("--skip-extension", action="store_true", help="Start only the API and web app.")
    args = parser.parse_args()

    ensure_env_file()
    errors = validate_environment()
    if args.check:
        if errors:
            for error in errors:
                print(f"[error] {error}")
            return 1
        print("[ok] Development prerequisites look good.")
        return 0
    if errors:
        for error in errors:
            print(f"[error] {error}")
        return 1
    return run(args.skip_extension)


if __name__ == "__main__":
    raise SystemExit(main())

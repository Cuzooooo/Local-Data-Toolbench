from __future__ import annotations

import argparse
import os
import platform
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from site import addsitedir
from pathlib import Path


APP_TITLE = "Local Data Toolbench"
APP_DIR_NAME = "LocalDataToolbench"
HOST = "127.0.0.1"


def project_python_executable(root: Path) -> Path | None:
    backend_root = root / "backend"
    for env_dir in sorted(backend_root.glob(".venv*")):
        for relative in ("bin/python", "bin/python3", "Scripts/python.exe"):
            candidate = env_dir / relative
            if candidate.exists():
                return candidate
    return None


def ensure_project_python(root: Path) -> None:
    candidate = project_python_executable(root)
    if candidate is None:
        return

    current = Path(sys.executable).resolve()
    target = candidate.resolve()
    if current == target:
        return

    os.execv(str(target), [str(target), *sys.argv])


def bootstrap_backend_environment(root: Path) -> None:
    backend_root = root / "backend"
    candidates = sorted(backend_root.glob(".venv*/lib/python*/site-packages"))
    for site_packages in candidates:
        addsitedir(str(site_packages))
        break

    if str(backend_root) not in sys.path:
        sys.path.insert(0, str(backend_root))


def resource_root() -> Path:
    bundled_root = getattr(sys, "_MEIPASS", None)
    if bundled_root:
        return Path(bundled_root)
    return Path(__file__).resolve().parent


def default_storage_root() -> Path:
    system = platform.system()
    if system == "Windows":
        base = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif system == "Darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / APP_DIR_NAME


def writable_storage_root(root: Path, preferred: Path) -> Path:
    try:
        preferred.mkdir(parents=True, exist_ok=True)
        return preferred
    except OSError:
        fallback = root / "backend" / "storage"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def first_available_port(preferred_port: int) -> int:
    for port in [preferred_port, 0]:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((HOST, port))
            except OSError:
                continue
            return int(sock.getsockname()[1])
    raise RuntimeError("No local port is available.")


def wait_for_backend(url: str, timeout_seconds: float = 15.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    last_error: Exception | None = None

    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=0.5) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError) as exc:
            last_error = exc
        time.sleep(0.2)

    raise RuntimeError(f"Backend did not start at {url}") from last_error


def configure_environment(root: Path, storage_root: Path) -> None:
    frontend_dist = root / "frontend" / "dist"

    if not (frontend_dist / "index.html").exists():
        raise RuntimeError(
            "Frontend build not found. Run `cd frontend` and `npm run build` before starting the desktop app."
        )

    os.environ.setdefault("LOCAL_DATA_TOOLBENCH_FRONTEND_DIST", str(frontend_dist))
    os.environ.setdefault("LOCAL_DATA_TOOLBENCH_STORAGE_DIR", str(storage_root))
    os.environ.setdefault("INSPECTION_CLEANER_FRONTEND_DIST", str(frontend_dist))
    os.environ.setdefault("INSPECTION_CLEANER_STORAGE_DIR", str(storage_root))


def start_backend(port: int) -> uvicorn.Server:
    import uvicorn

    config = uvicorn.Config(
        "app.main:app",
        host=HOST,
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="inspection-cleaner-backend", daemon=True)
    thread.start()
    return server


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=f"Start {APP_TITLE} as a desktop app.")
    parser.add_argument("--port", type=int, default=0, help="Preferred local backend port.")
    parser.add_argument(
        "--storage-dir",
        type=Path,
        default=default_storage_root(),
        help="Directory for the SQLite database, uploads, datasets, and exports.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    root = resource_root()
    ensure_project_python(root)
    bootstrap_backend_environment(root)
    storage_root = writable_storage_root(root, args.storage_dir.expanduser())
    configure_environment(root, storage_root)

    try:
        import webview
    except ImportError as exc:
        raise RuntimeError(
            "pywebview is not installed. Install backend requirements with `pip install -r backend/requirements.txt`."
        ) from exc

    port = first_available_port(args.port or 8000)
    base_url = f"http://{HOST}:{port}"
    server = start_backend(port)
    wait_for_backend(base_url)

    try:
        webview.create_window(APP_TITLE, base_url, width=1280, height=820, min_size=(1024, 680))
        webview.start()
    finally:
        server.should_exit = True

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"{APP_TITLE} failed to start: {exc}", file=sys.stderr)
        raise SystemExit(1)

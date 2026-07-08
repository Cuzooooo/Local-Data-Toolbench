import os
import platform
import sys
from pathlib import Path

from pydantic import BaseModel


def _resource_root() -> Path:
    bundled_root = getattr(sys, "_MEIPASS", None)
    if bundled_root:
        return Path(bundled_root)
    return Path(__file__).resolve().parents[2]


def _default_storage_root() -> Path:
    configured_storage = os.getenv("LOCAL_DATA_TOOLBENCH_STORAGE_DIR") or os.getenv(
        "INSPECTION_CLEANER_STORAGE_DIR"
    )
    if configured_storage:
        return Path(configured_storage).expanduser()

    backend_root = Path(__file__).resolve().parents[1]
    return backend_root / "storage"


def desktop_storage_root() -> Path:
    configured_storage = os.getenv("LOCAL_DATA_TOOLBENCH_STORAGE_DIR") or os.getenv(
        "INSPECTION_CLEANER_STORAGE_DIR"
    )
    if configured_storage:
        return Path(configured_storage).expanduser()

    system = platform.system()
    if system == "Windows":
        base = Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif system == "Darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "LocalDataToolbench"


class Settings(BaseModel):
    app_name: str = "Local Data Toolbench"
    backend_root: Path = Path(__file__).resolve().parents[1]
    project_root: Path = _resource_root()
    frontend_dist: Path = Path(
        os.getenv(
            "LOCAL_DATA_TOOLBENCH_FRONTEND_DIST",
            os.getenv("INSPECTION_CLEANER_FRONTEND_DIST", project_root / "frontend" / "dist"),
        )
    )
    storage_root: Path = _default_storage_root()
    database_path: Path = storage_root / "app.db"

    @property
    def uploads_dir(self) -> Path:
        return self.storage_root / "uploads"

    @property
    def datasets_dir(self) -> Path:
        return self.storage_root / "datasets"

    @property
    def exports_dir(self) -> Path:
        return self.storage_root / "exports"


settings = Settings()


def ensure_storage() -> None:
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.datasets_dir.mkdir(parents=True, exist_ok=True)
    settings.exports_dir.mkdir(parents=True, exist_ok=True)

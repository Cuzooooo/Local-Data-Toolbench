from pathlib import Path

import polars as pl
from sqlalchemy.orm import Session

from app.models import Project
from app.settings import settings


def empty_dataset() -> pl.DataFrame:
    return pl.DataFrame()


def dataset_path(project_id: str, version: int) -> Path:
    directory = settings.datasets_dir / project_id
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"v{version}.parquet"


def load_current_dataset(project: Project) -> pl.DataFrame:
    if not project.current_dataset_path:
        return empty_dataset()
    path = Path(project.current_dataset_path)
    if not path.exists():
        return empty_dataset()
    return pl.read_parquet(path)


def save_new_version(db: Session, project: Project, frame: pl.DataFrame) -> Path:
    next_version = project.current_version + 1
    path = dataset_path(project.id, next_version)
    frame.write_parquet(path)
    project.current_version = next_version
    project.current_dataset_path = str(path)
    db.add(project)
    db.commit()
    db.refresh(project)
    return path


def dataframe_sample(frame: pl.DataFrame, limit: int = 50) -> list[dict]:
    if frame.is_empty():
        return []
    return frame.head(limit).to_dicts()

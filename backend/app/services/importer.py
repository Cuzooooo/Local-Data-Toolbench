from pathlib import Path
from uuid import uuid4

import pandas as pd
import polars as pl
from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.models import Project, UploadedFile
from app.services.datasets import load_current_dataset, save_new_version
from app.settings import settings


def _safe_suffix(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    return suffix if suffix in {".csv", ".xlsx", ".xls"} else ".dat"


async def store_upload(project_id: str, upload: UploadFile) -> Path:
    upload_dir = settings.uploads_dir / project_id
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_path = upload_dir / f"{uuid4()}{_safe_suffix(upload.filename or '')}"
    content = await upload.read()
    stored_path.write_bytes(content)
    return stored_path


def _with_source_columns(frame: pl.DataFrame, source_file: str, sheet_name: str | None) -> pl.DataFrame:
    row_count = frame.height
    return frame.with_columns(
        [
            pl.lit(source_file).alias("source_file"),
            pl.lit(sheet_name or "").alias("source_sheet"),
            pl.Series("source_row", list(range(2, row_count + 2))),
        ]
    )


def _sheet_frame_to_polars(sheet_frame: pd.DataFrame) -> pl.DataFrame:
    cleaned = sheet_frame.dropna(how="all")
    columns: dict[str, list] = {}
    for index, column in enumerate(cleaned.columns):
        values = []
        for value in cleaned.iloc[:, index].tolist():
            values.append(value if pd.notna(value) else None)
        columns[str(column)] = values
    return pl.DataFrame(columns)


def parse_file(path: Path, original_filename: str) -> list[tuple[str | None, pl.DataFrame]]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        frame = pl.read_csv(path, infer_schema_length=5000, ignore_errors=True)
        return [(None, _with_source_columns(frame, original_filename, None))]

    if suffix in {".xlsx", ".xls"}:
        engine = "openpyxl" if suffix == ".xlsx" else "xlrd"
        try:
            sheets = pd.read_excel(path, sheet_name=None, dtype=str, engine=engine)
        except ImportError as exc:
            if suffix == ".xls":
                raise ValueError(
                    "Reading .xls files requires the xlrd dependency. "
                    "Install backend requirements again with `pip install -r backend/requirements.txt`."
                ) from exc
            raise ValueError(
                "Reading .xlsx files requires the openpyxl dependency. "
                "Install backend requirements again with `pip install -r backend/requirements.txt`."
            ) from exc
        except ValueError as exc:
            raise ValueError(f"Could not read Excel file '{original_filename}': {exc}") from exc
        frames: list[tuple[str | None, pl.DataFrame]] = []
        for sheet_name, sheet_frame in sheets.items():
            frame = _sheet_frame_to_polars(sheet_frame)
            frames.append((sheet_name, _with_source_columns(frame, original_filename, sheet_name)))
        return frames

    raise ValueError(f"Unsupported file type: {suffix}")


async def import_uploads(db: Session, project: Project, uploads: list[UploadFile]) -> list[UploadedFile]:
    imported_frames: list[pl.DataFrame] = []
    records: list[UploadedFile] = []

    for upload in uploads:
        if not upload.filename:
            continue
        stored_path = await store_upload(project.id, upload)
        parsed_frames = parse_file(stored_path, upload.filename)
        for sheet_name, frame in parsed_frames:
            imported_frames.append(frame)
            record = UploadedFile(
                project_id=project.id,
                original_filename=upload.filename,
                stored_path=str(stored_path),
                sheet_name=sheet_name,
                row_count=frame.height,
            )
            db.add(record)
            records.append(record)

    if imported_frames:
        current = load_current_dataset(project)
        all_frames = [] if current.is_empty() else [current]
        all_frames.extend(imported_frames)
        merged = pl.concat(all_frames, how="diagonal_relaxed")
        save_new_version(db, project, merged)

    db.commit()
    for record in records:
        db.refresh(record)
    return records

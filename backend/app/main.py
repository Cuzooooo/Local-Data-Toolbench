import json
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from app.settings import settings
from app.database import get_db, init_db
from app.models import ExportRecord, Project, RuleRun
from app.rules.engine import available_rules, run_rules
from app.schemas import (
    DatasetRead,
    ExportResponse,
    FieldMappingRequest,
    FieldMappingResponse,
    ProjectCreate,
    ProjectRead,
    RulesApplyRequest,
    RulesApplyResponse,
    RulesPreviewRequest,
    RulesPreviewResponse,
    STANDARD_FIELDS,
    ToolDefinitionRead,
    UploadedFileRead,
)
from app.services.datasets import dataframe_sample, load_current_dataset, save_new_version
from app.services.exporter import create_export, export_file
from app.services.field_mapping import suggest_mapping
from app.services.importer import import_uploads


app = FastAPI(title="Local Data Toolbench")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup() -> None:
    init_db()


def project_or_404(db: Session, project_id: str) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def project_read(project: Project) -> ProjectRead:
    return ProjectRead(
        id=project.id,
        name=project.name,
        current_version=project.current_version,
        field_mapping=json.loads(project.field_mapping_json or "{}"),
    )


TOOLS = [
    ToolDefinitionRead(
        id="inspection-cleaner",
        name="检验数据清洗",
        category="数据处理",
        description="导入 CSV/Excel 检验数据，完成字段标准化、去重、限值检查、异常标记和本地导出。",
    )
]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/tools", response_model=list[ToolDefinitionRead])
def tools() -> list[ToolDefinitionRead]:
    return TOOLS


@app.post("/tools/inspection-cleaner/sessions", response_model=ProjectRead)
def create_inspection_cleaner_session(
    db: Annotated[Session, Depends(get_db)],
) -> ProjectRead:
    project = Project(name="本地检验清洗任务")
    db.add(project)
    db.commit()
    db.refresh(project)
    return project_read(project)


@app.get("/rules")
def rules() -> list[dict]:
    return available_rules()


@app.post("/projects", response_model=ProjectRead)
def create_project(payload: ProjectCreate, db: Annotated[Session, Depends(get_db)]) -> ProjectRead:
    project = Project(name=payload.name)
    db.add(project)
    db.commit()
    db.refresh(project)
    return project_read(project)


@app.get("/projects/{project_id}", response_model=ProjectRead)
def get_project(project_id: str, db: Annotated[Session, Depends(get_db)]) -> ProjectRead:
    return project_read(project_or_404(db, project_id))


@app.post("/projects/{project_id}/files", response_model=list[UploadedFileRead])
async def upload_files(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    files: Annotated[list[UploadFile], File()],
) -> list[UploadedFileRead]:
    project = project_or_404(db, project_id)
    try:
        records = await import_uploads(db, project, files)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [
        UploadedFileRead(
            id=record.id,
            original_filename=record.original_filename,
            sheet_name=record.sheet_name,
            row_count=record.row_count,
        )
        for record in records
    ]


@app.get("/projects/{project_id}/field-mapping/suggestions", response_model=FieldMappingResponse)
def field_mapping_suggestions(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> FieldMappingResponse:
    project = project_or_404(db, project_id)
    frame = load_current_dataset(project)
    return FieldMappingResponse(mapping=suggest_mapping(frame.columns), standard_fields=STANDARD_FIELDS)


@app.post("/projects/{project_id}/field-mapping", response_model=FieldMappingResponse)
def save_field_mapping(
    project_id: str,
    payload: FieldMappingRequest,
    db: Annotated[Session, Depends(get_db)],
) -> FieldMappingResponse:
    project = project_or_404(db, project_id)
    project.field_mapping_json = json.dumps(payload.mapping, ensure_ascii=False)
    db.add(project)
    db.commit()
    return FieldMappingResponse(mapping=payload.mapping, standard_fields=STANDARD_FIELDS)


@app.get("/projects/{project_id}/datasets/current", response_model=DatasetRead)
def current_dataset(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
    limit: int = 100,
) -> DatasetRead:
    project = project_or_404(db, project_id)
    frame = load_current_dataset(project)
    return DatasetRead(
        columns=frame.columns,
        rows=dataframe_sample(frame, limit=limit),
        total_rows=frame.height,
        version=project.current_version,
    )


@app.post("/projects/{project_id}/rules/preview", response_model=RulesPreviewResponse)
def preview_rules(
    project_id: str,
    payload: RulesPreviewRequest,
    db: Annotated[Session, Depends(get_db)],
) -> RulesPreviewResponse:
    project = project_or_404(db, project_id)
    frame = load_current_dataset(project)
    context = {"field_mapping": json.loads(project.field_mapping_json or "{}")}
    preview_frame, previews, warnings = run_rules(frame, payload.rules, context)
    return RulesPreviewResponse(
        current_rows=frame.height,
        preview_rows=preview_frame.height,
        rule_previews=previews,
        sample_rows=dataframe_sample(preview_frame, limit=50),
        warnings=warnings,
    )


@app.post("/projects/{project_id}/rules/apply", response_model=RulesApplyResponse)
def apply_rules(
    project_id: str,
    payload: RulesApplyRequest,
    db: Annotated[Session, Depends(get_db)],
) -> RulesApplyResponse:
    project = project_or_404(db, project_id)
    frame = load_current_dataset(project)
    context = {"field_mapping": json.loads(project.field_mapping_json or "{}")}
    next_frame, previews, _warnings = run_rules(frame, payload.rules, context)
    rollback_version = project.current_version
    dataset_path = save_new_version(db, project, next_frame)

    for preview in previews:
        if not preview.enabled:
            continue
        run = RuleRun(
            project_id=project.id,
            rule_type=preview.rule_type,
            config_json=json.dumps(
                next(
                    (rule.model_dump() for rule in payload.rules if rule.id == preview.rule_id),
                    {},
                ),
                ensure_ascii=False,
            ),
            summary_json=json.dumps(preview.summary, ensure_ascii=False),
            dataset_path=str(dataset_path),
            version=project.current_version,
        )
        db.add(run)
    db.commit()

    return RulesApplyResponse(
        version=project.current_version,
        total_rows=next_frame.height,
        rule_runs=previews,
        rollback_version=rollback_version,
        sample_rows=dataframe_sample(next_frame, limit=50),
    )


@app.post("/projects/{project_id}/exports", response_model=ExportResponse)
def export_project(
    project_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> ExportResponse:
    project = project_or_404(db, project_id)
    record = create_export(db, project)
    summary = json.loads(record.summary_json)
    base = f"/projects/{project_id}/exports/{record.id}/download"
    return ExportResponse(
        export_id=record.id,
        files={
            "csv": f"{base}/csv",
            "xlsx": f"{base}/xlsx",
            "html": f"{base}/html",
        },
        summary=summary,
    )


@app.get("/projects/{project_id}/exports/{export_id}/download/{kind}")
def download_export(
    project_id: str,
    export_id: str,
    kind: str,
    db: Annotated[Session, Depends(get_db)],
) -> FileResponse:
    project_or_404(db, project_id)
    record = db.get(ExportRecord, export_id)
    if record is None or record.project_id != project_id:
        raise HTTPException(status_code=404, detail="Export not found")
    try:
        path = export_file(record, kind)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    media_types = {
        "csv": "text/csv",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "html": "text/html",
    }
    return FileResponse(
        path,
        media_type=media_types.get(kind, "application/octet-stream"),
        filename=Path(path).name,
    )


if settings.frontend_dist.exists():
    app.mount(
        "/",
        StaticFiles(directory=settings.frontend_dist, html=True),
        name="frontend",
    )

import html
import json
from pathlib import Path
from uuid import uuid4

import pandas as pd
from sqlalchemy.orm import Session

from app.models import ExportRecord, Project, RuleRun
from app.services.datasets import load_current_dataset
from app.settings import settings


def _frame_records(project: Project) -> list[dict]:
    return load_current_dataset(project).to_dicts()


def _filtered(records: list[dict], column: str) -> list[dict]:
    return [record for record in records if record.get(column) is True]


def _rule_run_records(db: Session, project_id: str) -> list[dict]:
    runs = (
        db.query(RuleRun)
        .filter(RuleRun.project_id == project_id)
        .order_by(RuleRun.created_at.asc())
        .all()
    )
    return [
        {
            "rule_type": run.rule_type,
            "version": run.version,
            "created_at": run.created_at.isoformat(),
            "summary": run.summary_json,
        }
        for run in runs
    ]


def _html_report(summary: dict, rule_runs: list[dict]) -> str:
    rows = "\n".join(
        f"<tr><td>{html.escape(run['rule_type'])}</td><td>{run['version']}</td>"
        f"<td>{html.escape(run['created_at'])}</td><td><pre>{html.escape(run['summary'])}</pre></td></tr>"
        for run in rule_runs
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Cleaning Report</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 32px; color: #1f2937; }}
    h1 {{ margin-bottom: 8px; }}
    .summary {{ display: grid; grid-template-columns: repeat(4, minmax(120px, 1fr)); gap: 12px; margin: 24px 0; }}
    .metric {{ border: 1px solid #d8dee9; border-radius: 8px; padding: 12px; }}
    .metric strong {{ display: block; font-size: 22px; margin-top: 4px; }}
    table {{ border-collapse: collapse; width: 100%; }}
    th, td {{ border: 1px solid #d8dee9; padding: 8px; text-align: left; vertical-align: top; }}
    th {{ background: #f3f6fb; }}
    pre {{ white-space: pre-wrap; margin: 0; }}
  </style>
</head>
<body>
  <h1>Inspection Data Cleaning Report</h1>
  <p>Project: {html.escape(summary["project_name"])}</p>
  <div class="summary">
    <div class="metric">Rows<strong>{summary["total_rows"]}</strong></div>
    <div class="metric">Anomalies<strong>{summary["anomaly_rows"]}</strong></div>
    <div class="metric">Duplicates<strong>{summary["duplicate_rows"]}</strong></div>
    <div class="metric">Version<strong>{summary["version"]}</strong></div>
  </div>
  <h2>Rule Runs</h2>
  <table>
    <thead><tr><th>Rule</th><th>Version</th><th>Time</th><th>Summary</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
</body>
</html>
"""


def create_export(db: Session, project: Project) -> ExportRecord:
    export_dir = settings.exports_dir / project.id / str(uuid4())
    export_dir.mkdir(parents=True, exist_ok=True)
    records = _frame_records(project)
    anomalies = _filtered(records, "has_anomaly")
    duplicates = _filtered(records, "duplicate_flag")
    rule_runs = _rule_run_records(db, project.id)
    summary = {
        "project_id": project.id,
        "project_name": project.name,
        "version": project.current_version,
        "total_rows": len(records),
        "anomaly_rows": len(anomalies),
        "duplicate_rows": len(duplicates),
        "rule_runs": len(rule_runs),
    }

    pd.DataFrame(records).to_csv(export_dir / "cleaned_data.csv", index=False)
    with pd.ExcelWriter(export_dir / "cleaning_report.xlsx", engine="xlsxwriter") as writer:
        pd.DataFrame(records).to_excel(writer, sheet_name="cleaned_data", index=False)
        pd.DataFrame(anomalies).to_excel(writer, sheet_name="anomalies", index=False)
        pd.DataFrame(duplicates).to_excel(writer, sheet_name="duplicates", index=False)
        pd.DataFrame(rule_runs).to_excel(writer, sheet_name="rule_runs", index=False)
        pd.DataFrame([summary]).to_excel(writer, sheet_name="summary", index=False)

    (export_dir / "cleaning_report.html").write_text(
        _html_report(summary, rule_runs),
        encoding="utf-8",
    )
    record = ExportRecord(
        project_id=project.id,
        export_dir=str(export_dir),
        summary_json=json.dumps(summary, ensure_ascii=False),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def export_file(record: ExportRecord, kind: str) -> Path:
    filenames = {
        "csv": "cleaned_data.csv",
        "xlsx": "cleaning_report.xlsx",
        "html": "cleaning_report.html",
    }
    if kind not in filenames:
        raise ValueError(f"Unknown export kind: {kind}")
    path = Path(record.export_dir) / filenames[kind]
    if not path.exists():
        raise FileNotFoundError(path)
    return path

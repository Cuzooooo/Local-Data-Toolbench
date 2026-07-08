from math import sqrt
from statistics import mean
from typing import Any

import pandas as pd
import polars as pl

from app.rules.base import CleaningRule, RuleContext, build_preview
from app.schemas import CleaningRuleRequest, RulePreviewRead


def _to_float(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


class AnomalyMarkingRule(CleaningRule):
    rule_type = "anomaly_marking"
    label = "Mark anomalies"

    def apply(
        self,
        frame: pl.DataFrame,
        config: CleaningRuleRequest,
        context: RuleContext,
    ) -> tuple[pl.DataFrame, RulePreviewRead]:
        if frame.is_empty():
            return frame, build_preview(config, 0, summary={"anomaly_rows": 0})

        required_columns = config.options.get(
            "required_columns",
            ["sn", "inspection_item", "measured_value"],
        )
        threshold = float(config.options.get("z_score_threshold", 3))
        rows = frame.to_dicts()
        values = [
            numeric
            for numeric in (_to_float(row.get("measured_value")) for row in rows)
            if numeric is not None
        ]
        avg = mean(values) if values else 0
        std = sqrt(sum((value - avg) ** 2 for value in values) / len(values)) if values else 0

        for row in rows:
            flags: list[str] = []
            for column in required_columns:
                if column in frame.columns and (row.get(column) is None or row.get(column) == ""):
                    flags.append(f"missing:{column}")
            if row.get("limit_violation") is True:
                flags.append("spec_violation")
            if row.get("result_conflict") is True:
                flags.append("result_conflict")
            if row.get("duplicate_flag") is True:
                flags.append("duplicate")
            if "unit" in frame.columns and (row.get("unit") is None or row.get("unit") == ""):
                flags.append("missing:unit")
            if "test_time" in frame.columns and row.get("test_time") not in (None, ""):
                parsed = pd.to_datetime(row.get("test_time"), errors="coerce")
                if pd.isna(parsed):
                    flags.append("invalid_time")

            numeric_value = _to_float(row.get("measured_value"))
            if numeric_value is not None and std > 0:
                z_score = abs((numeric_value - avg) / std)
                if z_score > threshold:
                    flags.append("extreme_outlier")

            row["anomaly_flags"] = ",".join(flags)
            row["has_anomaly"] = bool(flags)

        next_frame = pl.from_dicts(rows, infer_schema_length=None)
        affected = next_frame.filter(pl.col("has_anomaly"))
        summary = {
            "anomaly_rows": affected.height,
            "z_score_threshold": threshold,
            "required_columns": required_columns,
        }
        preview = build_preview(
            config,
            affected_rows=affected.height,
            sample=affected.head(10).to_dicts(),
            summary=summary,
        )
        return next_frame, preview

import polars as pl

from app.rules.base import CleaningRule, RuleContext, build_preview
from app.schemas import CleaningRuleRequest, RulePreviewRead


class MergeFilesRule(CleaningRule):
    rule_type = "merge_files"
    label = "Merge uploaded files"

    def apply(
        self,
        frame: pl.DataFrame,
        config: CleaningRuleRequest,
        context: RuleContext,
    ) -> tuple[pl.DataFrame, RulePreviewRead]:
        warnings: list[str] = []
        source_count = 0
        if "source_file" in frame.columns and not frame.is_empty():
            source_count = frame.select(pl.col("source_file").n_unique()).item()
        if source_count <= 1:
            warnings.append("Only one source file is present; merge rule has no data to combine.")
        preview = build_preview(
            config,
            affected_rows=frame.height,
            sample=frame.head(10).to_dicts() if not frame.is_empty() else [],
            warnings=warnings,
            summary={"source_files": source_count, "rows": frame.height},
        )
        return frame, preview

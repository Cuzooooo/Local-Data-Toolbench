import polars as pl

from app.rules.base import CleaningRule, RuleContext, build_preview
from app.schemas import CleaningRuleRequest, RulePreviewRead


class FieldStandardizationRule(CleaningRule):
    rule_type = "standardize_fields"
    label = "Standardize field names"

    def _rename_map(self, frame: pl.DataFrame, config: CleaningRuleRequest, context: RuleContext) -> tuple[dict[str, str], list[str]]:
        mapping = config.options.get("mapping") or context.get("field_mapping") or {}
        rename_map: dict[str, str] = {}
        warnings: list[str] = []
        for original, standard in mapping.items():
            if not original or not standard or original == standard:
                continue
            if original not in frame.columns:
                warnings.append(f"Column '{original}' is not in the current dataset.")
                continue
            if standard in frame.columns and standard != original:
                warnings.append(f"Target column '{standard}' already exists; '{original}' was not renamed.")
                continue
            rename_map[original] = standard
        return rename_map, warnings

    def apply(
        self,
        frame: pl.DataFrame,
        config: CleaningRuleRequest,
        context: RuleContext,
    ) -> tuple[pl.DataFrame, RulePreviewRead]:
        rename_map, warnings = self._rename_map(frame, config, context)
        next_frame = frame.rename(rename_map) if rename_map else frame
        before_after = [
            {"before": original, "after": standard}
            for original, standard in rename_map.items()
        ]
        preview = build_preview(
            config,
            affected_rows=frame.height if rename_map else 0,
            sample=next_frame.head(10).to_dicts() if not next_frame.is_empty() else [],
            warnings=warnings,
            before_after=before_after,
            summary={"renamed_columns": len(rename_map)},
        )
        return next_frame, preview

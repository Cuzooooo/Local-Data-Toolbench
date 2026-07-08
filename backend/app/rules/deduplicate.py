import polars as pl

from app.rules.base import CleaningRule, RuleContext, build_preview, missing_columns
from app.schemas import CleaningRuleRequest, RulePreviewRead


class DeduplicateRule(CleaningRule):
    rule_type = "deduplicate"
    label = "Deduplicate by selected columns"

    def validate_config(
        self,
        frame: pl.DataFrame,
        config: CleaningRuleRequest,
        context: RuleContext,
    ) -> list[str]:
        warnings = []
        if not config.target_columns:
            warnings.append("At least one target column is required for deduplication.")
        missing = missing_columns(frame, config.target_columns)
        if missing:
            warnings.append(f"Missing deduplication columns: {', '.join(missing)}.")
        return warnings

    def apply(
        self,
        frame: pl.DataFrame,
        config: CleaningRuleRequest,
        context: RuleContext,
    ) -> tuple[pl.DataFrame, RulePreviewRead]:
        warnings = self.validate_config(frame, config, context)
        if warnings:
            return frame, build_preview(config, 0, warnings=warnings)

        strategy = config.options.get("strategy", "keep_latest")
        time_column = config.options.get("time_column", "test_time")
        key_exprs = [
            pl.col(column).cast(pl.String).fill_null("")
            for column in config.target_columns
        ]
        with_key = frame.with_columns(
            pl.concat_str(key_exprs, separator="||").alias("__dedupe_key")
        )
        duplicate_rows = with_key.filter(pl.col("__dedupe_key").is_duplicated())
        duplicate_count = duplicate_rows.height

        if strategy == "mark_only":
            next_frame = with_key.with_columns(
                [
                    pl.col("__dedupe_key").is_duplicated().alias("duplicate_flag"),
                    pl.when(pl.col("__dedupe_key").is_duplicated())
                    .then(pl.col("__dedupe_key"))
                    .otherwise(None)
                    .alias("duplicate_group_key"),
                ]
            ).drop("__dedupe_key")
        else:
            sortable = with_key
            keep = "last"
            if strategy == "keep_earliest":
                keep = "first"
            if strategy in {"keep_latest", "keep_earliest"} and time_column in sortable.columns:
                sortable = sortable.sort(time_column, nulls_last=True)
            elif strategy in {"keep_latest", "keep_earliest"}:
                warnings.append(f"Time column '{time_column}' not found; using file order.")
            next_frame = sortable.unique(subset=["__dedupe_key"], keep=keep).drop("__dedupe_key")

        removed_rows = frame.height - next_frame.height
        preview = build_preview(
            config,
            affected_rows=duplicate_count if strategy == "mark_only" else removed_rows,
            sample=duplicate_rows.drop("__dedupe_key").head(10).to_dicts()
            if duplicate_count
            else [],
            warnings=warnings,
            summary={
                "strategy": strategy,
                "duplicate_rows": duplicate_count,
                "removed_rows": removed_rows,
                "key_columns": config.target_columns,
            },
        )
        return next_frame, preview

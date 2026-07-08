import polars as pl

from app.rules.base import CleaningRule, RuleContext, build_preview, missing_columns
from app.schemas import CleaningRuleRequest, RulePreviewRead


PASS_VALUES = ["PASS", "OK", "GOOD", "TRUE", "1"]
FAIL_VALUES = ["FAIL", "NG", "NOK", "BAD", "FALSE", "0"]


def normalized_result(column: str) -> pl.Expr:
    value = pl.col(column).cast(pl.String).str.to_uppercase().str.strip_chars()
    return (
        pl.when(value.is_in(PASS_VALUES))
        .then(pl.lit("PASS"))
        .when(value.is_in(FAIL_VALUES))
        .then(pl.lit("FAIL"))
        .otherwise(None)
    )


class SpecLimitCheckRule(CleaningRule):
    rule_type = "spec_limit_check"
    label = "Check specification limits"

    def validate_config(
        self,
        frame: pl.DataFrame,
        config: CleaningRuleRequest,
        context: RuleContext,
    ) -> list[str]:
        warnings = []
        required = ["measured_value"]
        missing = missing_columns(frame, required)
        if missing:
            warnings.append(f"Missing required columns: {', '.join(missing)}.")
        if "lower_limit" not in frame.columns and "upper_limit" not in frame.columns:
            warnings.append("At least one limit column is required: lower_limit or upper_limit.")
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

        measured = pl.col("measured_value").cast(pl.Float64, strict=False)
        lower = (
            pl.col("lower_limit").cast(pl.Float64, strict=False)
            if "lower_limit" in frame.columns
            else pl.lit(None, dtype=pl.Float64)
        )
        upper = (
            pl.col("upper_limit").cast(pl.Float64, strict=False)
            if "upper_limit" in frame.columns
            else pl.lit(None, dtype=pl.Float64)
        )
        lower_ok = lower.is_null() | (measured >= lower)
        upper_ok = upper.is_null() | (measured <= upper)
        computed = (
            pl.when(measured.is_not_null() & lower_ok & upper_ok)
            .then(pl.lit("PASS"))
            .when(measured.is_not_null())
            .then(pl.lit("FAIL"))
            .otherwise(None)
        )

        expressions = [
            computed.alias("computed_result"),
            (computed == "FAIL").fill_null(False).alias("limit_violation"),
        ]
        if "result" in frame.columns:
            expressions.append(
                (
                    normalized_result("result").is_not_null()
                    & computed.is_not_null()
                    & (normalized_result("result") != computed)
                )
                .fill_null(False)
                .alias("result_conflict")
            )
        else:
            expressions.append(pl.lit(False).alias("result_conflict"))

        next_frame = frame.with_columns(expressions)
        affected = next_frame.filter(pl.col("limit_violation") | pl.col("result_conflict"))
        preview = build_preview(
            config,
            affected_rows=affected.height,
            sample=affected.head(10).to_dicts(),
            warnings=warnings,
            summary={
                "limit_violations": next_frame.filter(pl.col("limit_violation")).height,
                "result_conflicts": next_frame.filter(pl.col("result_conflict")).height,
            },
        )
        return next_frame, preview

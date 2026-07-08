from abc import ABC, abstractmethod
from typing import Any

import polars as pl

from app.schemas import CleaningRuleRequest, RulePreviewRead


RuleContext = dict[str, Any]


class CleaningRule(ABC):
    rule_type: str
    label: str

    def validate_config(
        self,
        frame: pl.DataFrame,
        config: CleaningRuleRequest,
        context: RuleContext,
    ) -> list[str]:
        return []

    @abstractmethod
    def apply(
        self,
        frame: pl.DataFrame,
        config: CleaningRuleRequest,
        context: RuleContext,
    ) -> tuple[pl.DataFrame, RulePreviewRead]:
        raise NotImplementedError

    def disabled_preview(self, config: CleaningRuleRequest) -> RulePreviewRead:
        return RulePreviewRead(
            rule_id=config.id,
            rule_type=config.rule_type,
            enabled=False,
            summary={"status": "disabled"},
        )


def missing_columns(frame: pl.DataFrame, columns: list[str]) -> list[str]:
    return [column for column in columns if column not in frame.columns]


def sample_rows(frame: pl.DataFrame, limit: int = 10) -> list[dict[str, Any]]:
    if frame.is_empty():
        return []
    return frame.head(limit).to_dicts()


def build_preview(
    config: CleaningRuleRequest,
    affected_rows: int,
    sample: list[dict[str, Any]] | None = None,
    warnings: list[str] | None = None,
    summary: dict[str, Any] | None = None,
    before_after: list[dict[str, Any]] | None = None,
) -> RulePreviewRead:
    return RulePreviewRead(
        rule_id=config.id,
        rule_type=config.rule_type,
        enabled=config.enabled,
        affected_rows=affected_rows,
        sample_rows=sample or [],
        before_after=before_after or [],
        warnings=warnings or [],
        summary=summary or {},
    )

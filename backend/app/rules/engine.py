from typing import Any

import polars as pl

from app.rules.anomaly_marking import AnomalyMarkingRule
from app.rules.base import CleaningRule, RuleContext
from app.rules.deduplicate import DeduplicateRule
from app.rules.field_standardization import FieldStandardizationRule
from app.rules.merge_files import MergeFilesRule
from app.rules.spec_limit_check import SpecLimitCheckRule
from app.schemas import CleaningRuleRequest, RulePreviewRead


RULES: dict[str, CleaningRule] = {
    rule.rule_type: rule
    for rule in [
        MergeFilesRule(),
        FieldStandardizationRule(),
        DeduplicateRule(),
        SpecLimitCheckRule(),
        AnomalyMarkingRule(),
    ]
}


def sorted_rules(configs: list[CleaningRuleRequest]) -> list[CleaningRuleRequest]:
    return sorted(configs, key=lambda config: (config.order, config.id))


def run_rules(
    frame: pl.DataFrame,
    configs: list[CleaningRuleRequest],
    context: RuleContext,
) -> tuple[pl.DataFrame, list[RulePreviewRead], list[str]]:
    working = frame.clone()
    previews: list[RulePreviewRead] = []
    warnings: list[str] = []

    for config in sorted_rules(configs):
        rule = RULES.get(config.rule_type)
        if not config.enabled:
            if rule:
                previews.append(rule.disabled_preview(config))
            continue
        if rule is None:
            warning = f"Unknown rule type: {config.rule_type}."
            warnings.append(warning)
            previews.append(
                RulePreviewRead(
                    rule_id=config.id,
                    rule_type=config.rule_type,
                    enabled=config.enabled,
                    warnings=[warning],
                )
            )
            continue

        working, preview = rule.apply(working, config, context)
        previews.append(preview)
        warnings.extend(preview.warnings)

    return working, previews, warnings


def available_rules() -> list[dict[str, Any]]:
    return [
        {"rule_type": rule.rule_type, "label": rule.label}
        for rule in RULES.values()
    ]

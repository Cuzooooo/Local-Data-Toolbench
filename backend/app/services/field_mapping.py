from app.schemas import STANDARD_FIELDS


FIELD_ALIASES: dict[str, list[str]] = {
    "sn": ["sn", "serial", "serial no", "serial number", "s/n", "barcode"],
    "part_no": ["part", "part no", "part number", "pn", "model", "product"],
    "batch_no": ["batch", "batch no", "lot", "lot no", "lot number"],
    "work_order": ["work order", "wo", "mo", "order"],
    "inspection_item": ["item", "test item", "inspection item", "parameter", "feature"],
    "measured_value": ["value", "measured", "measurement", "result value", "reading"],
    "unit": ["unit", "uom"],
    "lower_limit": ["lower", "lsl", "lower limit", "min", "minimum"],
    "upper_limit": ["upper", "usl", "upper limit", "max", "maximum"],
    "result": ["result", "status", "judgement", "judgment", "pass/fail", "ok/ng"],
    "test_time": ["time", "test time", "datetime", "date time", "timestamp"],
}


def suggest_mapping(columns: list[str]) -> dict[str, str]:
    suggestions: dict[str, str] = {}
    used_targets: set[str] = set()
    for column in columns:
        normalized = column.strip().lower().replace("_", " ")
        if column in STANDARD_FIELDS:
            suggestions[column] = column
            used_targets.add(column)
            continue
        for standard, aliases in FIELD_ALIASES.items():
            if standard in used_targets:
                continue
            if normalized == standard.replace("_", " ") or any(alias in normalized for alias in aliases):
                suggestions[column] = standard
                used_targets.add(standard)
                break
    return suggestions

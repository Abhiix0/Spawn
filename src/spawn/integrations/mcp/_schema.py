"""JSON Schema for the existing I02 projection on successful tool calls."""


def _object(**properties: dict) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _array(items: dict) -> dict:
    return {"type": "array", "items": items}


EMPTY_OBJECT = _object()
_STRING = {"type": "string"}
_OPTIONAL_STRING = {"type": ["string", "null"]}
_COUNT = {"type": "integer", "minimum": 0}
_BOOLEAN = {"type": "boolean"}
_PATH = _object(path=_STRING)
_LOCATION = {
    **_object(path=_STRING, line={"type": "integer", "minimum": 1}, key=_STRING),
    "required": ["path"],
    "not": {"required": ["line", "key"]},
}
_EVIDENCE = {"evidence": _array(_PATH), "evidence_omitted": _BOOLEAN}
_DIAGNOSTIC_EVIDENCE = {**_EVIDENCE, "evidence": _array(_LOCATION)}

_RESULTS = {
    "inspect_repository": _object(
        structure=_array(_object(file_count=_COUNT, directory_count=_COUNT)),
        findings=_array(
            _object(category=_STRING, name=_STRING, state=_STRING, **_EVIDENCE)
        ),
    ),
    "onboard_repository": _object(
        entry_points=_array(
            _object(kind=_STRING, target=_STRING, state=_STRING, **_EVIDENCE)
        ),
        commands=_array(
            _object(
                category=_STRING,
                confidence=_STRING,
                argv={**_array(_STRING), "type": ["array", "null"]},
                cwd=_OPTIONAL_STRING,
                suggestion_omitted=_BOOLEAN,
                **_EVIDENCE,
            )
        ),
        config_files=_array(_PATH),
    ),
    "diagnose_repository": _object(
        outcomes=_array(
            _object(
                rule_id=_STRING,
                outcome=_STRING,
                reason=_STRING,
                finding_count=_COUNT,
                **_DIAGNOSTIC_EVIDENCE,
            )
        ),
        findings=_array(
            _object(
                rule_id=_STRING,
                kind=_STRING,
                severity=_STRING,
                title=_STRING,
                problem=_STRING,
                recommendation=_STRING,
                **_DIAGNOSTIC_EVIDENCE,
            )
        ),
    ),
}


def output_schema(operation: str) -> dict:
    return _object(
        schema_version={"const": "1.0"},
        operation={"const": operation},
        report_schema_version=_OPTIONAL_STRING,
        status={"enum": ["complete", "partial"]},
        coverage=_OPTIONAL_STRING,
        resource_limit=_OPTIONAL_STRING,
        omitted=_BOOLEAN,
        truncated=_BOOLEAN,
        results={"type": "object", "oneOf": [_RESULTS[operation], EMPTY_OBJECT]},
    )

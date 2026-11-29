from itertools import product

from jsonschema import Draft202012Validator
import pytest


@pytest.mark.parametrize("kind", ["model", "scores", "research"])
def test_class_arrays_require_the_exact_order(contract, kind):
    schemas = contract["components"]["schemas"]
    if kind == "model":
        schema = schemas["Model"]["properties"]["classes"]
        fields = None
    elif kind == "scores":
        schema = schemas["Classification"]["properties"]["scores"]
        fields = {"score": 0.4}
    else:
        research = schemas["Research"]["properties"]["classification"]["oneOf"][0]
        schema = research["properties"]["rows"]["items"]["properties"]["byClass"]
        fields = {"auc": 0.8, "recall": 0.6}

    validator = Draft202012Validator(schema)
    expected = ("MEL", "SK", "NV")
    for size in range(5):
        for labels in product((*expected, "OTHER"), repeat=size):
            value = list(labels) if fields is None else [
                {"classId": label, **fields} for label in labels
            ]
            assert validator.is_valid(value) == (labels == expected)


@pytest.mark.parametrize("score", [-0.1, 1.1, "0.4", None])
def test_score_schema_rejects_invalid_values(contract, score):
    schemas = contract["components"]["schemas"]
    validator = Draft202012Validator(schemas["Classification"])
    assert not validator.is_valid({
        "predictedClass": "MEL",
        "scores": [{"classId": label, "score": score} for label in ("MEL", "SK", "NV")],
    })


def test_schemas_and_local_references(contract):
    def check_references(value):
        if isinstance(value, dict):
            if "$ref" in value:
                reference = value["$ref"]
                assert reference.startswith("#/")
                target = contract
                for key in reference[2:].split("/"):
                    target = target[key]
                assert isinstance(target, dict)
            for child in value.values():
                check_references(child)
        elif isinstance(value, list):
            for child in value:
                check_references(child)

    for schema in contract["components"]["schemas"].values():
        Draft202012Validator.check_schema(schema)
    check_references(contract)


@pytest.mark.parametrize("route,conflict", [("analyze", set()), ("explain", {"409"})])
def test_inference_error_envelopes(contract, route, conflict):
    responses = contract["paths"][f"/api/{route}"]["post"]["responses"]
    errors = {"400", "403", "413", "415", "422", "500", "503"} | conflict
    assert set(responses) == {"200"} | errors
    schema = contract["components"]["schemas"]["ErrorResponse"]
    validator = Draft202012Validator(
        {**schema, "components": contract["components"]}
    )
    assert validator.is_valid({"error": {"code": "invalid_request", "message": "Invalid request."}})
    assert not validator.is_valid({"error": {"code": "invented", "message": "Invalid request."}})
    assert not validator.is_valid({"error": {"code": "invalid_request"}})
    for status in errors:
        assert responses[status]["content"]["application/json"]["schema"] == {
            "$ref": "#/components/schemas/ErrorResponse"
        }

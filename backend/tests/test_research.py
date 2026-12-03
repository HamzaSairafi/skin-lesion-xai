import csv
from collections import Counter
import json
from pathlib import Path
import shutil

from jsonschema import Draft202012Validator
import pytest

from backend.app import create_app


RESULTS = Path(__file__).resolve().parents[2] / "results"
SOURCES = {
    "classification": "run3/summary.csv",
    "localization": "gradcam_run3/summary_localisation.csv",
    "faithfulness": "gradcam_run3/summary_faithfulness.csv",
    "curves": "gradcam_run3/curves_mean.csv",
    "sanity": "gradcam_run3/summary_sanity.csv",
}
CLASSES = ("MEL", "SK", "NV")
BLOCKS = ("fc", "layer4", "layer3", "layer2", "layer1", "conv1")


def research(client, contract):
    response = client.get("/api/research")
    assert response.status_code == 200
    response_schema = contract["paths"]["/api/research"]["get"]["responses"]["200"]
    schema = response_schema["content"]["application/json"]["schema"]
    Draft202012Validator({**schema, "components": contract["components"]}).validate(response.json)
    return response.json


@pytest.fixture
def isolated(tmp_path):
    root = tmp_path / "sources"
    for name in (*SOURCES.values(), "run3/config.json", "gradcam_run3/config.json"):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(RESULTS / name, target)
    app = create_app()
    app.config["RESEARCH_RESULTS_DIR"] = root
    return app.test_client(), root


def test_committed_research_projects_recorded_results(contract, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for name in ("MODEL_MANIFEST", "UPLOAD_POLICY", "GALLERY_MANIFEST"):
        monkeypatch.setenv(f"LESIONCAM_{name}", str(tmp_path / name))
    client = create_app().test_client()
    assert client.get("/api/model").json["status"] == "unavailable"
    assert client.get("/api/health").json["uploadLimits"] is None
    data = research(client, contract)
    assert (data["experiment"], data["foldCount"]) == ("run3", 5)
    for (section, source), count in zip(SOURCES.items(), (7, 3, 3, 1212, 18)):
        rows = data[section]["rows"]
        assert len(rows) == count
        with (RESULTS / source).open(newline="", encoding="utf-8") as stream:
            originals = list(csv.DictReader(stream))
        for row, original in zip(rows, originals, strict=True):
            for key, value in row.items():
                if key == "byClass":
                    assert tuple(item["classId"] for item in value) == CLASSES
                    for item in value:
                        label = item["classId"]
                        assert item["auc"] == float(original[f"auc_{label}"])
                        assert item["recall"] == float(original[f"recall_{label}"])
                else:
                    raw = original[{"classId": "class", "row": "fold"}.get(key, key)]
                    assert value == (float(raw) if isinstance(value, (int, float)) else raw)
    assert [row["row"] for row in data["classification"]["rows"]] == [
        "0", "1", "2", "3", "4", "mean", "std",
    ]
    assert [(row["classId"], row["block"]) for row in data["sanity"]["rows"]] == [
        (label, block) for label in CLASSES for block in BLOCKS
    ]
    mean = data["classification"]["rows"][5]
    assert round(mean["macro_auc"], 4) == 0.8911
    assert round(mean["balanced_accuracy"], 4) == 0.7373
    assert all(row["centre_iou"] > row["iou"] for row in data["localization"]["rows"])
    sk = data["faithfulness"]["rows"][1]
    assert sk["deletion_auc"] > sk["deletion_random_auc"]
    with (RESULTS / "run3/splits.csv").open(newline="", encoding="utf-8") as stream:
        population = Counter(CLASSES[int(row["label"])] for row in csv.DictReader(stream))
    for section in ("localization", "faithfulness", "sanity"):
        assert all(row["n"] == population[row["classId"]] for row in data[section]["rows"])


@pytest.mark.parametrize("section", SOURCES)
def test_missing_csv_recovers_on_retry(isolated, contract, section):
    client, root = isolated
    path = root / SOURCES[section]
    original = path.read_bytes()
    path.unlink()
    data = research(client, contract)
    assert data[section]["error"]["code"] == "result_missing"
    assert "rows" not in data[section]
    assert all(data[key]["status"] == "ok" for key in SOURCES if key != section)
    path.write_bytes(original)
    assert research(client, contract)[section]["status"] == "ok"


@pytest.mark.parametrize(("section", "mutation"), [
    ("faithfulness", "syntax"),
    ("classification", "column"),
    ("classification", "missing"),
    ("localization", "missing"),
    ("curves", "missing"),
    ("sanity", "missing"),
    ("localization", "duplicate"),
    ("curves", "duplicate_key"),
    ("faithfulness", "nan"),
    ("sanity", "infinity"),
    ("classification", "range"),
    ("curves", "off_grid"),
])
def test_bad_csv_preserves_other_sources(isolated, contract, section, mutation):
    client, root = isolated
    path = root / SOURCES[section]
    lines = path.read_text(encoding="utf-8").splitlines()
    if mutation == "syntax":
        lines[1] = '"unterminated'
    elif mutation == "column":
        lines[0] = lines[0].replace("macro_auc", "unknown")
    elif mutation == "missing":
        lines.pop(1)
    elif mutation == "duplicate":
        lines[2] = lines[1]
    else:
        fields = lines[1].split(",")
        if mutation == "duplicate_key":
            lines[2] = ",".join([*fields[:3], "0.42"])
        else:
            column = {"nan": 2, "infinity": 2, "range": 2, "off_grid": 2}[mutation]
            fields[column] = {"nan": "nan", "infinity": "inf", "range": "1.1", "off_grid": "0.001"}[mutation]
            lines[1] = ",".join(fields)
    path.write_text("\n".join(lines), encoding="utf-8")
    data = research(client, contract)
    assert data[section]["error"]["code"] == "result_malformed"
    assert all(data[key]["status"] == "ok" for key in SOURCES if key != section)


@pytest.mark.parametrize(("source", "field", "value", "affected"), [
    ("run3", "classes", ["NV", "MEL", "SK"], {"classification"}),
    ("run3", "n_folds", 4, {"classification"}),
    ("gradcam_run3", "curve_steps", 99, {"curves"}),
    ("gradcam_run3", "cam_threshold", 0.6, {"localization"}),
    ("gradcam_run3", "sanity_blocks", ["fc"], {"sanity"}),
    ("gradcam_run3", "classes", ["NV", "MEL", "SK"], set(SOURCES) - {"classification"}),
])
def test_config_errors_only_affect_dependent_sections(isolated, contract, source, field, value, affected):
    client, root = isolated
    path = root / source / "config.json"
    config = json.loads(path.read_text(encoding="utf-8"))
    config[field] = value
    path.write_text(json.dumps(config), encoding="utf-8")
    data = research(client, contract)
    for section in SOURCES:
        if section in affected:
            assert data[section]["error"]["code"] == "result_malformed"
        else:
            assert data[section]["status"] == "ok"


@pytest.mark.parametrize("section", ["localization", "faithfulness", "sanity"])
def test_incorrect_historical_population_is_rejected(isolated, contract, section):
    client, root = isolated
    path = root / SOURCES[section]
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
        fields = reader.fieldnames
    rows[-1]["n"] = "1842"
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        writer.writerows(rows)
    response = research(client, contract)
    assert response[section]["error"]["code"] == "result_malformed"
    assert all(response[key]["status"] == "ok" for key in SOURCES if key != section)

"""Read and validate the committed Run 3 dashboard sources."""

import csv
from itertools import product
import json
from pathlib import Path

from flask import Blueprint, current_app, jsonify


research = Blueprint("research", __name__)
RESULTS_DIR = Path(__file__).resolve().parents[1] / "results"
CLASSES = ("MEL", "SK", "NV")
# Ground-truth label totals across all held-out images in results/run3/splits.csv.
POPULATION = {"MEL": 521, "SK": 386, "NV": 1843}
FOLDS = tuple(range(5))
CLASS_ROWS = tuple(map(str, FOLDS)) + ("mean", "std")
BLOCKS = ("fc", "layer4", "layer3", "layer2", "layer1", "conv1")
CURVES = ("deletion", "insertion", "deletion_random", "insertion_random")
CLASSIFICATION = ("macro_auc", "accuracy", "balanced_accuracy")
LOCALIZATION = ("energy", "iou", "centre_energy", "centre_iou")
FAITHFULNESS = ("deletion_auc", "insertion_auc", "deletion_random_auc", "insertion_random_auc")


def read_config(directory, **expected):
    config = json.loads((directory / "config.json").read_text(encoding="utf-8"))
    required = {
        "arch": "resnet50", "classes": list(CLASSES),
        "n_folds": len(FOLDS), "folds_to_run": list(FOLDS), **expected,
    }
    if not isinstance(config, dict) or not required.items() <= config.items():
        raise ValueError("Unexpected Run 3 configuration")


def csv_rows(path, columns, key, expected_keys):
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream, strict=True)
        header = reader.fieldnames or []
        if len(set(header)) != len(header) or not set(columns).issubset(header):
            raise ValueError("Invalid CSV header")
        rows = {}
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("Invalid CSV row width")
            identity = key(row)
            if identity in rows:
                raise ValueError("Duplicate research key")
            rows[identity] = row
    if rows.keys() != set(expected_keys):
        raise ValueError("Incomplete or unexpected research groups")
    return [rows[identity] for identity in expected_keys]


def number(raw, minimum=0):
    value = float(raw)
    if not minimum <= value <= 1:
        raise ValueError("Metric outside the expected range")
    return value


def sample_count(row):
    value = int(row["n"])
    if value != POPULATION[row["class"]]:
        raise ValueError("Sample count differs from the Run 3 population")
    return value


def metrics(row, columns):
    return {column: number(row[column]) for column in columns}


def classification(directory):
    read_config(directory)
    columns = ("fold", *CLASSIFICATION, *(
        f"{metric}_{label}" for label in CLASSES for metric in ("auc", "recall")
    ))
    rows = csv_rows(directory / "summary.csv", columns, lambda row: row["fold"], CLASS_ROWS)
    return [{
        "row": row["fold"], **metrics(row, CLASSIFICATION),
        "byClass": [{
            "classId": label, "auc": number(row[f"auc_{label}"]),
            "recall": number(row[f"recall_{label}"]),
        } for label in CLASSES],
    } for row in rows]


def class_summary(directory, filename, columns, **method):
    read_config(directory, eval_limit=None, **method)
    rows = csv_rows(directory / filename, ("class", "n", *columns), lambda row: row["class"], CLASSES)
    return [{"classId": row["class"], "n": sample_count(row), **metrics(row, columns)} for row in rows]


def curves(directory):
    steps = 100
    read_config(directory, eval_limit=None, curve_steps=steps, blur_kernel=11, blur_sigma=5.0)
    rows = csv_rows(
        directory / "curves_mean.csv", ("class", "curve", "fraction", "p"),
        lambda row: (row["class"], row["curve"], number(row["fraction"])),
        tuple(product(CLASSES, CURVES, (step / steps for step in range(steps + 1)))),
    )
    return [{"classId": row["class"], "curve": row["curve"], **metrics(row, ("fraction", "p"))}
            for row in rows]


def sanity(directory):
    read_config(directory, eval_limit=None, sanity_blocks=list(BLOCKS))
    rows = csv_rows(
        directory / "summary_sanity.csv", ("class", "block", "spearman", "ssim", "empty", "n"),
        lambda row: (row["class"], row["block"]), tuple(product(CLASSES, BLOCKS)),
    )
    return [{
        "classId": row["class"], "block": row["block"], "n": sample_count(row),
        "spearman": number(row["spearman"], -1), "ssim": number(row["ssim"], -1),
        "empty": number(row["empty"]),
    } for row in rows]


def section(label, reader, *args, **kwargs):
    try:
        return {"status": "ok", "rows": reader(*args, **kwargs)}
    except FileNotFoundError:
        code, detail = "result_missing", "a source or its configuration is missing"
    except (OSError, ValueError, csv.Error):
        code, detail = "result_malformed", "a source or its configuration could not be validated"
    return {"status": "error", "error": {"code": code, "message": f"{label}: {detail}."}}


@research.get("/api/research")
def research_results():
    root = Path(current_app.config.get("RESEARCH_RESULTS_DIR", RESULTS_DIR))
    explanations = root / "gradcam_run3"
    response = jsonify(
        experiment="run3", foldCount=len(FOLDS),
        classification=section("Classification", classification, root / "run3"),
        localization=section(
            "Localization", class_summary, explanations, "summary_localisation.csv",
            LOCALIZATION, cam_threshold=0.5, centre_sigma=0.25,
        ),
        faithfulness=section(
            "Faithfulness AUC", class_summary, explanations, "summary_faithfulness.csv",
            FAITHFULNESS, blur_kernel=11, blur_sigma=5.0,
        ),
        curves=section("Faithfulness curves", curves, explanations),
        sanity=section("Model randomization", sanity, explanations),
    )
    response.headers["Cache-Control"] = "no-store"
    return response

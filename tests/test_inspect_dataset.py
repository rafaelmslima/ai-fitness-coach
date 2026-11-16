"""Fixtures sintéticas pequenas: não são amostras reais do MM-Fit."""

import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from scripts.inspect_dataset import (
    inspect_csv,
    inspect_npy,
    inventory_directory,
    main,
    parse_mmfit_label,
)


@pytest.fixture
def labels_csv(tmp_path):
    path = tmp_path / "nomes_livres.csv"
    path.write_text(
        "0,29,2,squats\n"
        "30,59,3,bicep_curls\n"
        "60,89,4,jumping_jacks\n"
        "90,119,5,pushups\n"
        "120,149,6,squats\n"
        "150,179,7,biceps_curl\n",
        encoding="utf-8",
    )
    return path


def test_inventory_empty_and_nested_files(tmp_path):
    (tmp_path / ".gitkeep").touch()
    assert inventory_directory(tmp_path)["file_count"] == 0
    folder = tmp_path / "qualquer_sessao"
    folder.mkdir()
    (folder / "video.mp4").write_bytes(b"not a real video")
    (folder / "metadata.csv").write_bytes(b"a,b\n")
    report = inventory_directory(tmp_path)
    assert report["file_count"] == 2
    assert report["total_size_bytes"] == 20
    assert {item["path"] for item in report["files"]} == {
        "qualquer_sessao/video.mp4", "qualquer_sessao/metadata.csv"
    }


def test_csv_does_not_assume_header_or_columns(tmp_path):
    path = tmp_path / "custom.csv"
    path.write_text('title,value\n"text, with comma",4\nshort\n\n', encoding="utf-8")
    report = inspect_csv(path, preview_rows=2)
    assert report["row_count"] == 3
    assert report["blank_records_skipped"] == 1
    assert report["column_counts"] == {1: 1, 2: 2}
    assert report["preview"] == [["title", "value"], ["text, with comma", "4"]]
    assert report["header_assumed"] is False
    assert "sets_by_activity" not in report


def test_csv_explicit_delimiter_and_bom(tmp_path):
    path = tmp_path / "custom.csv"
    path.write_text("a;b\n1;2\n", encoding="utf-8-sig")
    assert inspect_csv(path, delimiter=";")["preview"] == [["a", "b"], ["1", "2"]]


def test_mmfit_counts_and_exact_target_spelling(labels_csv):
    report = inspect_csv(labels_csv, mmfit_labels=True, preview_rows=2)
    assert report["row_count"] == 6
    assert report["sets_by_activity"]["squats"] == 2
    assert report["repetitions_by_activity"]["squats"] == 8
    assert report["sets_by_activity"]["biceps_curl"] == 1
    assert report["target_set_count"] == 4  # Não inclui grafia diferente.
    assert len(report["target_preview"]) == 2
    assert report["target_preview"][1] == {
        "csv_record": 2, "start_frame": 30, "end_frame": 59,
        "repetitions": 3, "activity": "bicep_curls",
    }


def test_mmfit_filter_and_zero_preview(labels_csv):
    report = inspect_csv(
        labels_csv, mmfit_labels=True, exercises=["jumping_jacks"], preview_rows=0
    )
    assert report["target_set_count"] == 1
    assert report["target_preview"] == []
    assert report["preview"] == []
    assert report["sets_by_activity"]["squats"] == 2


@pytest.mark.parametrize("row", [
    ["0", "1", "2"],
    ["0", "1", "2", "squats", "extra"],
    ["start", "end", "reps", "activity"],
    ["0.5", "1", "2", "squats"],
    ["-1", "1", "2", "squats"],
    ["2", "1", "2", "squats"],
    ["0", "1", "-2", "squats"],
    ["0", "1", "2", " "],
])
def test_invalid_mmfit_record_is_rejected(row):
    with pytest.raises(ValueError, match="Registro 7"):
        parse_mmfit_label(row, 7)


def test_mmfit_does_not_silently_skip_header(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_text("start,end,reps,activity\n0,2,1,squats\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Registro 1"):
        inspect_csv(path, mmfit_labels=True)


def test_csv_limits_and_filter_preconditions(labels_csv):
    with pytest.raises(ValueError, match="excede"):
        inspect_csv(labels_csv, max_bytes=5)
    with pytest.raises(ValueError, match="exige"):
        inspect_csv(labels_csv, exercises=["squats"])
    with pytest.raises(ValueError, match="Prévia"):
        inspect_csv(labels_csv, preview_rows=-1)
    with pytest.raises(ValueError, match="delimitador"):
        inspect_csv(labels_csv, delimiter=";;")


def test_empty_csv_has_no_invented_labels(tmp_path):
    path = tmp_path / "empty.csv"
    path.touch()
    report = inspect_csv(path, mmfit_labels=True)
    assert report["row_count"] == 0
    assert report["sets_by_activity"] == {}
    assert report["target_set_count"] == 0


@pytest.mark.parametrize("shape", [(2, 3, 4), (0, 5), ()])
def test_npy_reports_observed_shape_and_preserves_file(tmp_path, shape):
    path = tmp_path / "arbitrary.npy"
    np.save(path, np.zeros(shape, dtype=np.float32))
    before = path.read_bytes()
    report = inspect_npy(path)
    assert report["shape"] == list(shape)
    assert report["dtype"] == "float32"
    assert report["element_count"] == np.zeros(shape).size
    assert report["payload_bytes"] == report["element_count"] * 4
    assert path.read_bytes() == before


def test_npy_rejects_pickled_objects_and_wrong_signature(tmp_path):
    path = tmp_path / "objects.npy"
    np.save(path, np.array([{"not": "numeric"}], dtype=object))
    with pytest.raises(ValueError):
        inspect_npy(path)
    path.write_bytes(b"not an npy")
    with pytest.raises(ValueError, match="assinatura"):
        inspect_npy(path)


def test_cli_reports_video_metadata_without_decoding(tmp_path, capsys):
    path = tmp_path / "video.mp4"
    path.write_bytes(b"invalid video bytes")
    assert main([str(path)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["inspection"] == "file_metadata"
    assert report["size_bytes"] == 19


@pytest.mark.parametrize("arguments", [
    ["missing.npy"],
    ["missing.csv", "--mmfit-labels"],
    ["data/raw", "--exercise", "squats"],
    ["data/raw", "--preview", "-1"],
])
def test_cli_errors_are_explicit(arguments, capsys):
    assert main(arguments) == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert "error" in json.loads(output.err)


def test_cli_runs_directly_as_documented(labels_csv):
    script = Path(__file__).resolve().parents[1] / "scripts" / "inspect_dataset.py"
    process = subprocess.run(
        [sys.executable, str(script), str(labels_csv), "--mmfit-labels",
         "--exercise", "jumping_jacks"],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert process.returncode == 0, process.stderr
    report = json.loads(process.stdout)
    assert report["target_set_count"] == 1
    assert report["target_preview"][0]["csv_record"] == 3

"""Reproduz o estudo RA-17 com MediaPipe e gera evidências por clipe."""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from importlib.metadata import version
import json
import os
from pathlib import Path
import re
from shutil import which
import subprocess

import cv2
import numpy as np

from src.data.acquisition import digest
from src.models.video_engine import DEFAULT_MODEL, ROOT, majority_vote
from src.pipeline.real_analysis import analyze_video_detailed
from scripts.inspect_video import inspect_video

EXCLUDED = {4, 7, 9}
CFR = {"fps25": 25, "fps24": 24, "fps20": 20, "fps15": 15}
VARIANTS = ("identity30", *CFR, "vfr", "fps60dup")


@dataclass(frozen=True)
class Clip:
    id: str
    participant: int
    exercise: str
    source: Path
    start: int
    end: int
    metadata_sha256: str


def list_clips(data: Path):
    clips = {}
    candidates = data.glob("processed/supervised_preparation/stage4_3*/v1/segments/*/segment_result.json")
    for manifest in sorted(candidates):
        prepared = json.loads(manifest.read_text(encoding="utf-8"))
        participant = prepared["participant_id"]
        if participant in EXCLUDED:
            continue
        path = manifest.parent / "pose/metadata.json"
        if not path.is_file() and prepared.get("reused_original_pose_and_features"):
            path = (data.parent / prepared["pose_path"] / "metadata.json").resolve()
            if not path.is_relative_to(data / "processed/poses"):
                raise ValueError(f"Origem da pose fora da preparação em {manifest}.")
        receipt = json.loads(path.read_text(encoding="utf-8"))
        segment = receipt["segment"]
        if segment != prepared["segment"] or receipt.get("participant_id", participant) != participant:
            raise ValueError(f"Proveniência de pose divergente em {manifest}.")
        if not re.fullmatch(r"w\d{2}", segment["session"]) or not re.fullmatch(r"w\d{2}-row\d+", segment["id"]):
            raise ValueError(f"Sessão ou segmento inválido em {path}.")
        session = segment["session"]
        source = data / f"raw/mm-fit/{session}/{session}_rgb.mp4"
        bounds = segment["video_frames"]
        clip = Clip(segment["id"], participant, segment["exercise"], source, bounds["start"], bounds["end"], digest(path))
        if clip.id in clips:
            previous = clips[clip.id]
            if (previous.start, previous.end, previous.participant, previous.exercise) != (clip.start, clip.end, clip.participant, clip.exercise):
                raise ValueError(f"Metadados conflitantes para {clip.id}.")
        else:
            if not source.is_file():
                raise FileNotFoundError(source)
            clips[clip.id] = clip
    if not clips:
        raise ValueError("Nenhum clipe elegível.")
    return list(clips.values())


def nearest_filter(frames, fps):
    indices = [round(k * 30 / fps) for k in range((frames - 1) * fps // 30 + 1)]
    selection = "+".join(f"eq(n,{i})" for i in indices)
    return f"select='{selection}',settb=1/30000,setpts=N*{30000 // fps}"


def make_variants(clip: Clip, folder: Path, ffmpeg: str):
    count = clip.end - clip.start + 1
    capture = cv2.VideoCapture(str(clip.source), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 2])
    if not capture.isOpened():
        raise ValueError(f"Não foi possível abrir a fonte de {clip.id}.")
    lossless = folder / "source_lossless.avi"
    try:
        if not capture.set(cv2.CAP_PROP_POS_FRAMES, clip.start):
            raise ValueError(f"Não foi possível posicionar o recorte {clip.id}.")
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        writer = cv2.VideoWriter(str(lossless), cv2.VideoWriter_fourcc(*"FFV1"), 30, (width, height))
        try:
            if not writer.isOpened():
                raise ValueError("OpenCV não abriu o intermediário FFV1 sem perdas.")
            origin = None
            for i in range(count):
                ok, frame = capture.read()
                if not ok or frame.shape != (height, width, 3):
                    raise ValueError(f"Quadro ausente ou resolução divergente em {clip.id}.")
                pts = capture.get(cv2.CAP_PROP_POS_MSEC)
                if origin is None:
                    origin = pts
                if abs(pts - origin - i * 1000 / 30) > .5 or capture.get(cv2.CAP_PROP_POS_FRAMES) != clip.start + i + 1:
                    raise ValueError(f"Intervalo ou cadência original divergente em {clip.id}.")
                writer.write(frame)
        finally:
            writer.release()
    finally:
        capture.release()
    filters = [
        ("ref30", "null", 30),
        *((name, nearest_filter(count, fps), fps) for name, fps in CFR.items()),
        ("vfr", "settb=1/30000,setpts='N*1000+150*sin(N*PI/2)',select='not(eq(mod(n,50),29))'", None),
        ("fps60dup", "fps=60", 60),
    ]
    paths = {name: folder / f"{name}.mp4" for name, _, _ in filters}
    for name, expression, fps in filters:
        timing = (["-r", str(fps), "-fps_mode", "cfr"] if fps else
                  ["-enc_time_base", "1:30000", "-fps_mode", "vfr"])
        subprocess.run([
            ffmpeg, "-hide_banner", "-loglevel", "error", "-n", "-threads", "1", "-i", str(lossless),
            "-an", "-vf", expression, "-filter_threads", "1", "-c:v", "mpeg4", "-threads", "1",
            "-q:v", "3", "-pix_fmt", "yuv420p", *timing, str(paths[name]),
        ], check=True, timeout=120)
        info = inspect_video(paths[name])
        expected = {
            "ref30": count, "fps60dup": count * 2, "vfr": count - len(range(29, count, 50)),
        }
        frames = expected[name] if name in expected else (count - 1) * fps // 30 + 1
        if info["frame_count_reported"] != frames:
            raise ValueError(f"{clip.id}/{name}: esperado {frames}, recebido {info['frame_count_reported']} quadros.")
    lossless.unlink()
    return paths


def compare(reference, observed):
    base = reference.classification
    changed = observed.classification
    lookup = {w["frame_start"]: w for w in changed.windows}
    predictions = [
        [w["prediction"], lookup.get(w["frame_start"], {}).get("prediction")]
        for w in base.windows
    ]
    aligned = [
        (w["features"], lookup[w["frame_start"]]["features"])
        for w in base.windows if w["frame_start"] in lookup
    ]
    differences = [
        [abs(a - b) if a is not None and b is not None else None for a, b in zip(x, y)]
        for x, y in aligned
    ]
    lhs, rhs = reference.result.repetitions, observed.result.repetitions
    return {
        "class_equal": reference.result.exercise == observed.result.exercise,
        "outcome_equal": (reference.result.status, reference.result.exercise) == (observed.result.status, observed.result.exercise),
        "count_abs_delta": abs(lhs - rhs) if lhs is not None and rhs is not None else None,
        "window_predictions_equal": sum(a is not None and a == b for a, b in predictions),
        "window_predictions_reference": sum(a is not None for a, _ in predictions),
        "windows_reference": len(base.windows),
        "windows_variant": len(changed.windows),
        "windows_aligned": len(aligned),
        "window_feature_abs_delta": differences,
    }


def summarize(path, result):
    classification = result.classification
    return {
        "sha256": digest(path), "result": asdict(result.result),
        "windows": [w["prediction"] for w in classification.windows],
        "resampling": classification.metadata["resampling"],
        "timings_seconds": {**result.timings_seconds, **classification.metadata["timings_seconds"]},
    }


def same_arrays(strict, grid):
    return all(
        name in grid and value.dtype == grid[name].dtype and value.shape == grid[name].shape
        and value.tobytes() == grid[name].tobytes()
        for name, value in strict.items()
    )


def evaluate_one(clip, output, ffmpeg, human_count):
    cv2.setNumThreads(1)
    folder = output / clip.id
    folder.mkdir()
    paths = make_variants(clip, folder, ffmpeg)
    ref = analyze_video_detailed(str(paths["ref30"]), temporal_mode="strict")
    base = ref.classification
    study = {"clip": {**asdict(clip), "source": clip.source.name}, "human_count": human_count,
             "reference": summarize(paths["ref30"], ref), "variants": {}}
    for name in VARIANTS:
        path = paths["ref30" if name == "identity30" else name]
        result = analyze_video_detailed(str(path))
        variant = summarize(path, result)
        variant.update(compare(ref, result))
        variant["human_abs_delta"] = (abs(result.result.repetitions - human_count)
                                      if result.result.repetitions is not None and human_count is not None else None)
        if name == "identity30":
            variant["identity"] = (
                bool(base.arrays) and ref.result == result.result and base.result == result.classification.result
                and base.windows == result.classification.windows and base.votes == result.classification.votes
                and same_arrays(base.arrays, result.classification.arrays)
            )
        study["variants"][name] = variant
    (folder / "result.json").write_text(json.dumps(study, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    return study


def aggregate(studies):
    summary = {}
    for name in VARIANTS:
        rows = [study["variants"][name] for study in studies]
        conclusive = [row for study, row in zip(studies, rows) if study["reference"]["result"]["exercise"] is not None]
        count_deltas = [row["count_abs_delta"] for row in rows if row["count_abs_delta"] is not None]
        class_matches = sum(row["class_equal"] for row in conclusive)
        count_matches = sum(delta <= 1 for delta in count_deltas)
        deltas = [pair for row in rows for pair in row["window_feature_abs_delta"]]
        p95 = [
            float(np.percentile(values, 95)) if values else None
            for values in ([pair[column] for pair in deltas if pair[column] is not None] for column in range(36))
        ]
        summary[name] = {
            "class_matches": class_matches, "class_denominator": len(conclusive),
            "outcome_matches": sum(row["outcome_equal"] for row in rows), "total": len(rows),
            "numeric_counts": sum(row["result"]["repetitions"] is not None for row in rows),
            "count_within_one": count_matches, "count_comparable": len(count_deltas),
            "window_matches": sum(row["window_predictions_equal"] for row in rows),
            "window_denominator": sum(row["window_predictions_reference"] for row in rows),
            "window_aligned": sum(row["windows_aligned"] for row in rows),
            "p95_abs_feature_delta": p95,
            "median_seconds": float(np.median([row["timings_seconds"]["total"] for row in rows])),
            "meets_thresholds": (bool(conclusive and count_deltas)
                                 and class_matches * 100 >= 95 * len(conclusive)
                                 and count_matches * 100 >= 90 * len(count_deltas)),
        }
    return summary


def analyze_saved_windows(source: Path) -> dict:
    """Compara janelas alinhadas no relatório existente, sem abrir vídeos."""
    report = json.loads(source.read_bytes())
    variants = {}
    for name in VARIANTS:
        metrics = dict(clips_with_final_window_lost=0, aligned_windows=0, comparable_predictions=0,
                       changed_predictions=0, lost_eligibility=0, gained_eligibility=0,
                       eligible_reference_windows_lost_at_end=0, changed_outcomes=[])
        for study in report["clips"]:
            reference = study["reference"]["windows"]
            variant = study["variants"][name]
            observed = variant["windows"]
            aligned = min(len(reference), len(observed))
            if aligned != variant["windows_aligned"]:
                raise ValueError(f"Janelas sem alinhamento por posição em {study['clip']['id']}/{name}.")
            missing = reference[aligned:]
            metrics["clips_with_final_window_lost"] += bool(missing)
            metrics["eligible_reference_windows_lost_at_end"] += sum(p is not None for p in missing)
            metrics["aligned_windows"] += aligned
            for before, after in zip(reference, observed):
                if before is None:
                    metrics["gained_eligibility"] += after is not None
                elif after is None:
                    metrics["lost_eligibility"] += 1
                else:
                    metrics["comparable_predictions"] += 1
                    metrics["changed_predictions"] += before != after
            if not variant["outcome_equal"]:
                metrics["changed_outcomes"].append({
                    "clip": study["clip"]["id"], "reference_windows": reference, "variant_windows": observed,
                    "reference_class": study["reference"]["result"]["exercise"],
                    "variant_class": variant["result"]["exercise"],
                    "reference_class_without_tail": majority_vote([p for p in reference[:aligned] if p is not None])["exercise"],
                })
        variants[name] = metrics
    return {"schema_version": 1, "source_sha256": digest(source), "source_code_commit": report["code_commit"],
            "total_clips": len(report["clips"]), "variants": variants}


def render(report):
    checks = report["summary"]
    text = [
        "# Validação RA-17 com MediaPipe real", "",
        "Os resultados abaixo usam variantes geradas a partir de recortes MM-Fit.",
        "Os limiares foram registrados no [protocolo](ra17_protocol_v1.md).", "",
        f"- Identidade em CFR de 30 FPS: **{report['identity_count']}/{len(report['clips'])}**.",
        f"- Menor cadência CFR aprovada: **{report['chosen_min_fps']} FPS**.",
        f"- Commit avaliado: `{report['code_commit']}`.", "",
        "| Variante | Classe | Resultado total | Contagem ±1 | Contagem numérica | Votos por janela | P95 máx. das 36 colunas | Mediana (s) | Critérios |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for name, s in checks.items():
        p95 = max((x for x in s["p95_abs_feature_delta"] if x is not None), default=0)
        text.append(f"| {name} | {s['class_matches']}/{s['class_denominator']} | {s['outcome_matches']}/{s['total']} | "
                    f"{s['count_within_one']}/{s['count_comparable']} | {s['numeric_counts']}/{s['total']} | "
                    f"{s['window_matches']}/{s['window_denominator']} | {p95:.4g} | {s['median_seconds']:.2f} | "
                    f"{'atingidos' if s['meets_thresholds'] else 'abaixo do limiar'} |")
    text.extend(["", "O P95 por coluna, os hashes dos modelos e dos MP4, as previsões por janela e os resultados",
                 "de todos os clipes estão no [JSON](ra17_fps_validation_v1.json).", "",
                 "## Referências humanas", "",
                 "| Segmento | Humano | strict | 25 | 24 | 20 | 15 | VFR | 60 sintético |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|"])
    for study in report["clips"]:
        if study["human_count"] is None:
            continue
        counts = [study["human_count"], study["reference"]["result"]["repetitions"]]
        counts.extend(study["variants"][name]["result"]["repetitions"] for name in (*CFR, "vfr", "fps60dup"))
        text.append(f"| {study['clip']['id']} | " + " | ".join("—" if x is None else str(x) for x in counts) + " |")
    text.extend(["", "## Gravação nativa", "",
                 "Os resultados da tabela são todos de recortes regravados. A avaliação externa tem protocolo próprio."])
    return "\n".join(text) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--data", type=Path, help="Raiz dos dados para a execução com MediaPipe.")
    mode.add_argument("--addendum", type=Path, help="JSON existente para análise das janelas, sem inferência.")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.addendum:
        summary = analyze_saved_windows(args.addendum)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(summary, stream, ensure_ascii=False, allow_nan=False, indent=2)
            stream.write("\n")
        return 0
    ffmpeg = which("ffmpeg")
    if not ffmpeg or args.workers < 1:
        parser.error("Adicione FFmpeg ao PATH e use pelo menos um worker.")
    clips = list_clips(args.data.resolve())
    output = args.output.resolve()
    output.mkdir(parents=True)
    human = {
        row["segment_id"]: row["complete_cycles"]
        for row in json.loads((ROOT / "docs/manifests/counting_human_reference_v1.json").read_text(encoding="utf-8"))["entries"]
    }
    if not human.keys() <= {clip.id for clip in clips}:
        raise ValueError("O estudo deve conter as nove referências humanas.")
    git = ["git", "-c", "safe.directory=*", "-C", str(ROOT)]
    code_commit = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    report = {
        "code_commit": code_commit,
        "code_sha256": {name: digest(ROOT / name) for name in (
            "scripts/verify_ra17.py", "src/models/temporal_grid.py", "src/models/video_engine.py",
            "src/pipeline/real_analysis.py", "src/counting/counter_v2.py", "docs/reports/ra17_protocol_v1.md",
        )},
        "artifacts": {p.name: digest(p) for p in (
            DEFAULT_MODEL / "random_forest.joblib", DEFAULT_MODEL / "feature_schema.json",
            ROOT / "models/pretrained/pose_landmarker_full_float16_official.task",
        )},
        "packages": {p: version(p) for p in ("mediapipe", "opencv-contrib-python", "scikit-learn", "numpy")},
        "ffmpeg": subprocess.check_output([ffmpeg, "-version"], text=True).splitlines()[0],
        "excluded_participants": sorted(EXCLUDED),
    }
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "threads;2"
    studies = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        jobs = {pool.submit(evaluate_one, clip, output, ffmpeg, human.get(clip.id)): clip.id for clip in clips}
        for completed in as_completed(jobs):
            studies.append(completed.result())
            print(f"{len(studies)}/{len(clips)}: {jobs[completed]}", flush=True)
    report["clips"] = sorted(studies, key=lambda row: row["clip"]["id"])
    report["identity_count"] = sum(row["variants"]["identity30"]["identity"] for row in studies)
    report["summary"] = aggregate(studies)
    approved = [fps for name, fps in CFR.items() if report["summary"][name]["meets_thresholds"]]
    report["chosen_min_fps"] = min(approved, default=29) if report["identity_count"] == len(studies) else None
    (output / "ra17_fps_validation_v1.json").write_text(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    (output / "ra17_fps_validation_v1.md").write_text(render(report), encoding="utf-8")
    return 0 if report["chosen_min_fps"] is not None else 1


if __name__ == "__main__":
    raise SystemExit(main())

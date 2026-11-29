"""Avalie vídeos externos com referências humanas registradas antes da inferência."""

import argparse
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, fields
from datetime import UTC, datetime
import hashlib
import json
from math import isfinite
from pathlib import Path
from statistics import median
import sys
from time import perf_counter
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.pipeline.contract import AnalysisResult, Exercise

EXERCISES = ("squats", "bicep_curls", "jumping_jacks")
RESULT_FIELDS = {field.name for field in fields(AnalysisResult)}
MAX_UPLOAD_BYTES = 100 * 1024 * 1024


@dataclass(frozen=True)
class Clip:
    file: Path
    participant_id: str
    exercise: Exercise
    human_repetitions: int
    phone_model: str
    capture_fps: float
    orientation: str
    duration_seconds: float
    curl: dict | None


Analyzer = Callable[[Path], tuple[AnalysisResult, int | None]]


def read_clip(row: dict, videos: Path) -> Clip:
    """Confira a anotação e resolva apenas MP4s contidos na pasta de vídeos."""
    if not isinstance(row, dict):
        raise ValueError("Cada vídeo precisa de uma anotação JSON.")
    name = row.get("file")
    if (not isinstance(name, str) or any(char in name for char in "/\\:")
            or Path(name).suffix.lower() != ".mp4"):
        raise ValueError("file deve ser o nome de um MP4 dentro da pasta de vídeos.")
    repetitions = row.get("human_repetitions")
    if type(repetitions) is not int or repetitions < 0:
        raise ValueError(f"{name}: preencha human_repetitions com um inteiro não negativo.")
    participant = row.get("participant_id")
    if not isinstance(participant, str) or not participant.strip() or participant.strip().upper() == "EXEMPLO":
        raise ValueError(f"{name}: informe o pseudônimo real da coleta no lugar de EXEMPLO.")
    if row.get("consent") is not True or row.get("outside_mmfit") is not True:
        raise ValueError(f"{name}: confirme consentimento e participação fora do MM-Fit.")
    if row.get("single_person_full_body") is not True:
        raise ValueError(f"{name}: confirme pessoa única e corpo inteiro no quadro.")
    exercise = row.get("exercise")
    if exercise not in EXERCISES:
        raise ValueError(f"{name}: exercício ausente ou desconhecido.")
    model, fps, orientation = row.get("phone_model"), row.get("capture_fps"), row.get("orientation")
    duration = row.get("duration_seconds")
    if not isinstance(model, str) or not model.strip():
        raise ValueError(f"{name}: informe o modelo do celular.")
    if type(fps) not in (int, float) or not 0 < fps < float("inf"):
        raise ValueError(f"{name}: capture_fps deve ser um número positivo e finito.")
    if orientation not in ("portrait", "landscape"):
        raise ValueError(f"{name}: orientation deve ser portrait ou landscape.")
    if type(duration) not in (int, float) or not 5 <= duration <= 20:
        raise ValueError(f"{name}: duration_seconds deve estar entre 5 e 20.")
    curl = row.get("curl")
    if exercise == "bicep_curls":
        if not isinstance(curl, dict) or curl.get("mode") not in ("bilateral", "alternating"):
            raise ValueError(f"{name}: informe a modalidade de rosca em curl.mode.")
        left, right = curl.get("left"), curl.get("right")
        if any(type(count) is not int or count < 0 for count in (left, right)):
            raise ValueError(f"{name}: preencha as contagens humanas dos dois braços.")
        mode = curl["mode"]
        valid_total = left == right == repetitions if mode == "bilateral" else left + right == repetitions
        if not valid_total:
            raise ValueError(f"{name}: total humano incompatível com a modalidade e os braços.")
        curl = {"mode": mode, "left": left, "right": right}
    elif curl is not None:
        raise ValueError(f"{name}: os dados por braço pertencem somente à rosca.")
    path = (videos / name).resolve()
    if not path.is_relative_to(videos) or not path.is_file():
        raise ValueError(f"{name}: vídeo não encontrado na pasta indicada.")
    return Clip(path, participant.strip(), exercise, repetitions, model.strip(), fps, orientation, duration, curl)


def read_manifest(data: dict, videos: Path) -> list[Clip]:
    if (not isinstance(data, dict) or type(data.get("manifest_version")) is not int
            or data["manifest_version"] != 1 or not isinstance(data.get("videos"), list)):
        raise ValueError("O manifesto deve ter manifest_version=1 e uma lista videos.")
    if not videos.is_dir():
        raise ValueError("A pasta de vídeos não existe.")
    clips = [read_clip(row, videos) for row in data["videos"]]
    if len({clip.file for clip in clips}) != len(clips):
        raise ValueError("Cada vídeo deve aparecer uma única vez no manifesto.")
    participants = {clip.participant_id for clip in clips}
    if len(participants) < 2 or len({clip.phone_model.casefold() for clip in clips}) < 2:
        raise ValueError("A coleta exige pelo menos duas pessoas externas e dois modelos de celular.")
    coverage = Counter((clip.participant_id, clip.exercise) for clip in clips)
    missing = [(participant, exercise) for participant in sorted(participants)
               for exercise in EXERCISES if coverage[participant, exercise] < 2]
    if missing:
        details = ", ".join(f"{participant}/{exercise}" for participant, exercise in missing)
        raise ValueError(f"São necessários dois vídeos por pessoa e exercício. Faltam: {details}.")
    return clips


def measure_fps(path: Path) -> float | None:
    """Meça FPS pela mediana de diferenças dos PTS da trilha, inclusive via API."""
    import cv2

    capture = cv2.VideoCapture()
    intervals = []
    previous = None
    try:
        capture.open(str(path))
        while capture.grab():
            pts = capture.get(cv2.CAP_PROP_POS_MSEC)
            if not isfinite(pts) or pts < 0 or (previous is not None and pts <= previous):
                return None
            if previous is not None:
                intervals.append(pts - previous)
            previous = pts
    except cv2.error:
        return None
    finally:
        capture.release()
    measured = 1000 / median(intervals) if intervals else None
    return measured if measured is not None and isfinite(measured) else None


def analyze_locally(path: Path) -> tuple[AnalysisResult, None]:
    from src.pipeline.real_analysis import analyze_video_detailed

    return analyze_video_detailed(str(path)).result, None


class NoRedirect(HTTPRedirectHandler):
    """Mantenha os vídeos no destino explicitamente informado pelo operador."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def api_analyzer(url: str) -> Analyzer:
    base = urlsplit(url)
    if (base.scheme not in ("http", "https") or not base.hostname or base.username is not None
            or base.password is not None or base.query or base.fragment
            or base.path.rstrip("/") not in ("", "/api/v1")):
        raise ValueError("Use a origem HTTP(S) da API ou a URL base terminada em /api/v1.")
    endpoint = f"{base.scheme}://{base.netloc}/api/v1"
    opener = build_opener(NoRedirect())
    with opener.open(f"{endpoint}/health", timeout=15) as health:
        status = json.load(health)
    if not isinstance(status, dict) or status.get("analysis_mode") != "real" or status.get("engine_available") is not True:
        raise ValueError("A API precisa estar em modo real, com engine_available=true.")

    def analyze(path: Path) -> tuple[AnalysisResult, int]:
        if path.stat().st_size > MAX_UPLOAD_BYTES:
            raise ValueError("O vídeo supera o limite de 100 MiB da API.")
        boundary = uuid4().hex
        form = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="video.mp4"\r\n'
                "Content-Type: video/mp4\r\n\r\n").encode("ascii")
        body = form + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode("ascii")
        request = Request(f"{endpoint}/analyze", data=body,
                          headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            response = opener.open(request, timeout=120)
        except HTTPError as error:
            response = error
        with response:
            if response.headers.get("X-Analysis-Mode") != "real":
                raise ValueError("Resposta da API sem confirmação de modo real.")
            payload = json.load(response)
            if not isinstance(payload, dict) or payload.keys() != RESULT_FIELDS:
                raise ValueError("Resposta incompatível com o contrato REST v1.")
            for key in ("confidence", "duration_seconds"):
                if type(payload[key]) is int:
                    payload[key] = float(payload[key])
            result = AnalysisResult(**payload)
            if (response.status == 200) != (result.status == "success"):
                raise ValueError("Status HTTP e resultado de análise incompatíveis.")
            return result, response.status

    return analyze


def evaluate(clips: list[Clip], analyze: Analyzer, fps_from: Callable[[Path], float | None]) -> list[dict]:
    rows = []
    for clip in clips:
        measured_fps = fps_from(clip.file)
        http_status = None
        started = perf_counter()
        try:
            result, http_status = analyze(clip.file)
        except Exception as error:
            # Uma falha de transporte ou do motor não elimina o vídeo do denominador.
            result = AnalysisResult(status="error", message=f"[EVALUATION_FAILURE] {type(error).__name__}: {error}")
        rows.append({
            "file": clip.file.name,
            "participant_id": clip.participant_id,
            "exercise": clip.exercise,
            "predicted_exercise": result.exercise,
            "human_repetitions": clip.human_repetitions,
            "predicted_repetitions": result.repetitions,
            "human_curl": clip.curl,
            "phone_model": clip.phone_model,
            "orientation": clip.orientation,
            "declared_duration_seconds": clip.duration_seconds,
            "capture_fps": clip.capture_fps,
            "measured_fps": measured_fps,
            "status": result.status,
            "http_status": http_status,
            "warnings": result.warnings,
            "message": result.message,
            "processing_seconds": perf_counter() - started,
        })
    return rows


def summarize(rows: list[dict]) -> dict:
    count = len(rows)
    correct = [row for row in rows if row["predicted_exercise"] == row["exercise"]]
    numeric_count = sum(row["predicted_repetitions"] is not None for row in rows)
    errors = [abs(row["predicted_repetitions"] - row["human_repetitions"])
              for row in correct if row["predicted_repetitions"] is not None]
    classified = sum(row["predicted_exercise"] is not None for row in rows)
    return {
        "videos": count,
        "classification_correct": len(correct),
        "classification_accuracy": len(correct) / count,
        "classification_inconclusive": count - classified,
        "count_numeric": numeric_count,
        "count_coverage": numeric_count / count,
        "count_inconclusive_after_classification": classified - numeric_count,
        "count_comparable": len(errors),
        "count_exact": errors.count(0),
        "count_exact_rate": errors.count(0) / len(errors) if errors else None,
        "count_mae": sum(errors) / len(errors) if errors else None,
    }


def markdown(report: dict) -> str:
    def cell(value) -> str:
        if value is None:
            return "—"
        if isinstance(value, float):
            return f"{value:.2f}"
        return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")

    lines = [
        "# Avaliação externa v1", "",
        f"Execução em {report['recorded_at_utc']} (UTC), modo {report['mode']}.", "",
        "| Vídeo | Exercício humano | Exercício previsto | Ciclos humanos | Ciclos previstos | Estado | HTTP | FPS medido | Tempo (s) | Mensagem e avisos |",
        "| --- | --- | --- | ---: | ---: | --- | ---: | ---: | ---: | --- |",
    ]
    row_keys = ("file", "exercise", "predicted_exercise", "human_repetitions", "predicted_repetitions", "status",
                "http_status", "measured_fps", "processing_seconds")
    for row in report["videos"]:
        values = [row[key] for key in row_keys] + [" / ".join([row["message"], *row["warnings"]])]
        lines.append("| " + " | ".join(map(cell, values)) + " |")
    lines.extend([
        "", "## Agregados", "",
        "| Grupo | Acurácia | Classe inconclusiva | Cobertura de contagem | Contagem inconclusiva após classificar | Exatas nas comparáveis | MAE |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for group, summary in report["aggregates"].items():
        n = summary["videos"]
        comparable = summary["count_comparable"]
        exact = (f"{summary['count_exact']}/{comparable} ({summary['count_exact_rate']:.1%})"
                 if comparable else "0/0 (—)")
        lines.append(
            f"| {group} | {summary['classification_correct']}/{n} ({summary['classification_accuracy']:.1%}) "
            f"| {summary['classification_inconclusive']} "
            f"| {summary['count_numeric']}/{n} ({summary['count_coverage']:.1%}) "
            f"| {summary['count_inconclusive_after_classification']} | {exact} | {cell(summary['count_mae'])} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path, help="Manifesto preenchido antes da execução.")
    parser.add_argument("--videos", required=True, type=Path, help="Pasta com os MP4s da coleta externa.")
    parser.add_argument("--api", help="Origem ou URL base /api/v1 de uma API em modo real.")
    args = parser.parse_args(argv)
    try:
        manifest = args.manifest.read_bytes()
        clips = read_manifest(json.loads(manifest.decode("utf-8-sig")), args.videos.resolve())
        analyze = api_analyzer(args.api) if args.api else analyze_locally
    except (OSError, ValueError) as error:
        parser.error(str(error))
    recorded_at = datetime.now(UTC)
    rows = evaluate(clips, analyze, measure_fps)
    aggregates = {"total": summarize(rows)}
    for exercise in EXERCISES:
        aggregates[exercise] = summarize([row for row in rows if row["exercise"] == exercise])
    report = {
        "recorded_at_utc": recorded_at.isoformat(),
        "mode": "api" if args.api else "local",
        "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
        "videos": rows,
        "aggregates": aggregates,
    }
    output = ROOT / ".local/external_eval" / f"{recorded_at:%Y%m%dT%H%M%S%fZ}"
    output.mkdir(parents=True, exist_ok=False)
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                                        encoding="utf-8")
    (output / "report.md").write_text(markdown(report), encoding="utf-8")
    print(f"Relatórios locais em {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

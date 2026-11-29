"""Inspeção local de vídeo e prévias derivadas; nunca altera o original.

A origem do CSV é uma hipótese explícita, não uma conclusão automática.
Exemplo: python scripts/inspect_video.py video.mp4 --labels labels.csv
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import sys

import cv2
import numpy as np

if __package__:
    from .inspect_dataset import TARGET_EXERCISES, file_metadata, inspect_csv
else:
    from inspect_dataset import TARGET_EXERCISES, file_metadata, inspect_csv


@contextmanager
def open_video(path: Path):
    file_metadata(path)  # Apenas arquivos locais regulares; não abre URL/câmera.
    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            raise ValueError(f"Não foi possível abrir o vídeo: {path}")
        yield capture
    finally:
        capture.release()


def frame_to_seconds(video_index: int, fps: float) -> float:
    """Tempo nominal CFR de um índice do VÍDEO baseado em zero, relativo ao início.

    Não converte automaticamente o sistema de referência do CSV.
    """
    if not isinstance(video_index, int) or video_index < 0:
        raise ValueError("Índice do vídeo deve ser inteiro não negativo.")
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("FPS deve ser finito e positivo.")
    return video_index / fps


def annotation_to_video_index(frame: int, *, origin: int, offset_frames: int = 0) -> int:
    """Hipótese: índice_video = frame_csv - origem_csv + deslocamento."""
    if origin not in (0, 1) or not isinstance(frame, int) or not isinstance(offset_frames, int):
        raise ValueError("Frame/deslocamento devem ser inteiros; origem deve ser 0 ou 1.")
    return frame - origin + offset_frames


def inspect_video(path: Path, *, require_fps: bool = True, require_frame_count: bool = True) -> dict:
    with open_video(path) as capture:
        fps = float(capture.get(cv2.CAP_PROP_FPS))
        raw_count = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        count = int(raw_count) if math.isfinite(raw_count) else None
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        usable_fps = math.isfinite(fps) and fps > 0
        usable_count = count is not None and count > 0
        if (require_fps and not usable_fps) or (require_frame_count and not usable_count) or min(width, height) <= 0:
            raise ValueError("Metadados de vídeo ausentes ou inválidos.")
        return {
            **file_metadata(path), "opencv_version": cv2.__version__,
            "backend": capture.getBackendName(), "fps_reported": fps if usable_fps else None,
            "frame_count_reported": count, "width": width, "height": height,
            "duration_nominal_seconds": count / fps if usable_fps and usable_count else None,
            "last_frame_nominal_seconds": (count - 1) / fps if usable_fps and usable_count else None,
            "duration_note": "count/FPS é duração nominal; timestamps são auditados separadamente.",
        }


def annotation_intervals(
    labels_path: Path, metadata: dict, *, origin: int | None = None, offset_frames: int = 0
) -> list[dict]:
    if origin is None and offset_frames != 0:
        raise ValueError("Deslocamento exige origem explícita.")
    report = inspect_csv(labels_path, mmfit_labels=True, preview_rows=10000)
    if report["target_set_count"] > len(report["target_preview"]):
        raise ValueError("Limite de registros excedido; não usar uma prévia incompleta.")
    intervals = []
    for label in report["target_preview"]:
        item = dict(label)
        item.update(mapping_status="not_mapped", origin_hypothesis=origin, offset_frames=offset_frames)
        if origin is not None:
            start = annotation_to_video_index(label["start_frame"], origin=origin, offset_frames=offset_frames)
            end = annotation_to_video_index(label["end_frame"], origin=origin, offset_frames=offset_frames)
            valid = 0 <= start <= end < metadata["frame_count_reported"]
            item.update(
                mapping_status="unverified_hypothesis", video_start_index=start,
                video_end_index=end, within_video_bounds=valid,
                nominal_start_seconds=frame_to_seconds(start, metadata["fps_reported"]) if valid else None,
                nominal_end_seconds=frame_to_seconds(end, metadata["fps_reported"]) if valid else None,
            )
        intervals.append(item)
    return intervals


def sample_indices(start: int, end: int, count: int = 5) -> list[int]:
    if min(start, end) < 0 or end < start or count < 2:
        raise ValueError("Intervalo inválido ou quantidade de amostras menor que dois.")
    return sorted({start + round((end - start) * i / (count - 1)) for i in range(count)})


def preview_indices(start: int, end: int, fps: float, frame_count: int) -> list[int]:
    """Cinco pontos internos e contexto de um segundo antes/depois dos limites."""
    frame_to_seconds(start, fps)
    if end >= frame_count:
        raise ValueError("Limite da anotação fora do vídeo.")
    margin = max(1, round(fps))
    return sorted(set([max(0, start-margin), *sample_indices(start, end), min(frame_count-1, end+margin)]))


def frame_hash(frame: np.ndarray) -> str:
    return hashlib.sha256(frame.tobytes()).hexdigest()


def read_frame(capture, index: int) -> tuple[np.ndarray, dict]:
    if not isinstance(index, int) or index < 0:
        raise ValueError("Índice deve ser inteiro não negativo.")
    count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    if index >= count:
        raise ValueError(f"Frame {index} fora dos {count} frames reportados.")
    if not capture.set(cv2.CAP_PROP_POS_FRAMES, index):
        raise ValueError(f"Backend recusou seek para {index}.")
    ok, frame = capture.read()
    if not ok or frame is None:
        raise ValueError(f"Falha ao decodificar frame {index}.")
    next_index = float(capture.get(cv2.CAP_PROP_POS_FRAMES))
    if abs(next_index - (index + 1)) > 0.1:
        raise ValueError(f"Seek retornou posição inesperada: {next_index}.")
    return frame, {
        "video_index": index, "reported_next_index": next_index,
        "timestamp_msec_reported": float(capture.get(cv2.CAP_PROP_POS_MSEC)),
        "decoded_sha256": frame_hash(frame),
    }


def scan_video(path: Path, indices: list[int] | None = None, *, progress: bool = False) -> dict:
    """Decodifica sequencialmente e mede timestamps, sem inferir a origem do CSV."""
    metadata = inspect_video(path)
    requested = set(indices or []) | {0, metadata["frame_count_reported"] - 1}
    if any(index < 0 or index >= metadata["frame_count_reported"] for index in requested):
        raise ValueError("Amostra sequencial fora dos limites.")
    samples = []
    count = duplicates = backwards = 0
    first = previous = last = None
    max_residual = 0.0
    min_delta = max_delta = None
    with open_video(path) as capture:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            timestamp = float(capture.get(cv2.CAP_PROP_POS_MSEC))
            if not math.isfinite(timestamp):
                raise ValueError("Timestamp não finito reportado pelo backend.")
            if first is None:
                first = timestamp
            if previous is not None:
                delta = timestamp - previous
                duplicates += delta == 0
                backwards += delta < 0
                min_delta = delta if min_delta is None else min(min_delta, delta)
                max_delta = delta if max_delta is None else max(max_delta, delta)
            max_residual = max(max_residual, abs((timestamp - first) - count * 1000 / metadata["fps_reported"]))
            if count in requested:
                samples.append({"video_index": count, "timestamp_msec_reported": timestamp,
                                "decoded_sha256": frame_hash(frame)})
            count += 1
            if progress and count % 10000 == 0:
                print(f"Decoded {count}/{metadata['frame_count_reported']} frames", file=sys.stderr, flush=True)
            previous = last = timestamp
    return {
        "decoded_frame_count": count,
        "matches_reported_frame_count": count == metadata["frame_count_reported"],
        "first_timestamp_msec_reported": first, "last_timestamp_msec_reported": last,
        "duplicate_timestamp_steps": duplicates, "backwards_timestamp_steps": backwards,
        "min_timestamp_step_msec": min_delta, "max_timestamp_step_msec": max_delta,
        "max_nominal_timestamp_residual_msec": max_residual, "samples": samples,
        "note": "Timestamps do backend; não demonstram a origem dos frames no CSV.",
    }


def generate_previews(
    path: Path, intervals: list[dict], output: Path, *, scan: dict | None = None,
    clip_seconds: float = 4.0, tile_width: int = 256,
) -> dict:
    if not math.isfinite(clip_seconds) or not 0 < clip_seconds <= 5:
        raise ValueError("Prévia deve ter mais de zero e no máximo cinco segundos.")
    if not 64 <= tile_width <= 640:
        raise ValueError("Largura da miniatura fora do limite 64..640.")
    if not intervals or any(not item.get("within_video_bounds", False) for item in intervals):
        raise ValueError("Prévias exigem intervalos mapeados e dentro do vídeo.")
    if output.exists():
        raise ValueError("Diretório de saída já existe; nenhuma prévia será sobrescrita.")
    metadata = inspect_video(path)
    height = round(tile_width * metadata["height"] / metadata["width"])
    reference = {item["video_index"]: item["decoded_sha256"] for item in (scan or {}).get("samples", [])}
    output.mkdir(parents=True, exist_ok=False)
    artifacts = []
    reads = []
    with open_video(path) as capture:
        for activity in TARGET_EXERCISES:
            selected = [item for item in intervals if item["activity"] == activity]
            if not selected:
                continue
            sheet = np.full((50 + len(selected) * (height + 48), tile_width * 7, 3), 245, dtype=np.uint8)
            cv2.putText(sheet, f"{activity} | CSV mapping is a hypothesis", (8, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 0, 0), 1)
            for row, item in enumerate(selected):
                for column, index in enumerate(preview_indices(item["video_start_index"], item["video_end_index"], metadata["fps_reported"], metadata["frame_count_reported"])):
                    frame, info = read_frame(capture, index)
                    if index in reference:
                        info["matches_sequential_decode"] = info["decoded_sha256"] == reference[index]
                        if not info["matches_sequential_decode"]:
                            raise ValueError(f"Seek diverge da decodificação sequencial no frame {index}.")
                    reads.append(info)
                    y, x = 50 + row * (height + 48), column * tile_width
                    sheet[y:y+height, x:x+tile_width] = cv2.resize(frame, (tile_width, height))
                    cv2.putText(sheet, f"row {item['csv_record']} | idx {index}", (x+3, y+height+17), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 0), 1)
                    cv2.putText(sheet, f"PTS {info['timestamp_msec_reported']/1000:.3f}s", (x+3, y+height+35), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 0), 1)
            image_path = output / f"{activity}_contact.jpg"
            if not cv2.imwrite(str(image_path), sheet):
                raise ValueError("Falha ao gravar folha de contato.")
            artifacts.append({"path": str(image_path), "kind": "contact_sheet", "activity": activity})
            chosen = next((item for item in selected if item["repetitions"] >= 5), selected[0])
            start = (chosen["video_start_index"] + chosen["video_end_index"]) // 2
            end = min(chosen["video_end_index"], start + round(clip_seconds * metadata["fps_reported"]) - 1)
            width = 480
            clip_height = max(2, round(width * metadata["height"] / metadata["width"]) // 2 * 2)
            clip_path = output / f"{activity}_preview.mp4"
            writer = cv2.VideoWriter(str(clip_path), cv2.VideoWriter_fourcc(*"mp4v"), metadata["fps_reported"], (width, clip_height))
            if not writer.isOpened():
                raise ValueError("Codec mp4v indisponível para a prévia.")
            try:
                first_frame, _ = read_frame(capture, start)
                for index in range(start, end + 1):
                    if index == start:
                        frame = first_frame
                    else:
                        ok, frame = capture.read()
                        if not ok:
                            raise ValueError("Falha ao ler sequência da prévia.")
                    small = cv2.resize(frame, (width, clip_height))
                    cv2.putText(small, f"{activity} | idx {index}", (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 1)
                    writer.write(small)
            finally:
                writer.release()
            artifacts.append({"path": str(clip_path), "kind": "clip", "activity": activity,
                              "csv_record": chosen["csv_record"], "video_start_index": start,
                              "video_end_index": end, "frame_count": end-start+1,
                              "duration_nominal_seconds": (end-start+1)/metadata["fps_reported"],
                              "note": "Derivado redimensionado/recomprimido, sem áudio; original preservado."})
    return {"artifacts": artifacts, "random_access_samples": reads,
            "alignment_status": "requires_visual_review; exact CSV origin not established"}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--annotation-origin", type=int, choices=(0, 1))
    parser.add_argument("--offset-frames", type=int, default=0)
    parser.add_argument("--scan", action="store_true", help="Decodificar todos os frames e auditar timestamps.")
    parser.add_argument("--previews", type=Path, help="Diretório NOVO para folhas de contato e clipes curtos.")
    parser.add_argument("--report", type=Path, help="Arquivo JSON NOVO; também exibe resultado no terminal.")
    args = parser.parse_args(argv)
    try:
        if args.report and args.report.exists():
            raise ValueError("Relatório já existe; não será sobrescrito.")
        if (args.annotation_origin is not None or args.offset_frames or args.previews) and not args.labels:
            raise ValueError("Mapeamento/prévias exigem --labels.")
        if args.offset_frames and args.annotation_origin is None:
            raise ValueError("Deslocamento exige origem explícita.")
        report = {"metadata": inspect_video(args.video), "alignment_status": "not_established"}
        if args.labels:
            report["labels_source"] = {**file_metadata(args.labels), "sha256": hashlib.sha256(args.labels.read_bytes()).hexdigest()}
        intervals = annotation_intervals(args.labels, report["metadata"], origin=args.annotation_origin, offset_frames=args.offset_frames) if args.labels else []
        report["target_intervals"] = intervals
        indices = [index for item in intervals if item.get("within_video_bounds") for index in preview_indices(item["video_start_index"], item["video_end_index"], report["metadata"]["fps_reported"], report["metadata"]["frame_count_reported"])]
        if args.scan:
            report["sequential_scan"] = scan_video(args.video, indices, progress=True)
        if args.previews:
            report["previews"] = generate_previews(args.video, intervals, args.previews, scan=report.get("sequential_scan"))
        payload = json.dumps(report, indent=2)
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            with args.report.open("x", encoding="utf-8") as stream:
                stream.write(payload + "\n")
        print(payload)
        return 0
    except (OSError, ValueError, cv2.error) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

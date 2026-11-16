"""Manifesto de trechos parciais: sugestões não equivalem a aprovação humana."""

from datetime import datetime
import math
from pathlib import PurePosixPath
import re


EXERCISES = ("squats", "bicep_curls", "jumping_jacks")
STATUSES = ("pending_human", "approved_human", "rejected_human")
ASSESSMENTS = ("candidate_interior", "doubtful_alignment", "needs_review", "reliable_interior")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def relative_path(value):
    require(isinstance(value, str) and bool(value), "Caminho vazio/inválido.")
    path = PurePosixPath(value)
    require(not path.is_absolute() and ".." not in path.parts and ":" not in value and "\\" not in value,
            "Use caminho relativo ao projeto, com barras /, sem travessia.")


def frame_interval(value, frame_count=None):
    require(isinstance(value, dict), "Intervalo deve ser objeto com start/end.")
    start, end = value.get("start"), value.get("end")
    require(type(start) is int and type(end) is int and 0 <= start <= end,
            "Frames devem ser inteiros não negativos e ordenados.")
    if frame_count is not None:
        require(end < frame_count, "Intervalo fora do vídeo.")
    return start, end


def central_candidate(start, end, window_frames):
    """Janela central; só sugere quando sobra outra janela inteira como margem."""
    frame_interval({"start": start, "end": end})
    require(type(window_frames) is int and window_frames > 0, "Janela inválida.")
    length = end - start + 1
    if length < 2 * window_frames:
        return None
    first = start + (length - window_frames) // 2
    return {"start": first, "end": first + window_frames - 1}


def build_manifest(session, video, labels, annotations, *, window_frames, context_frames, step_frames):
    entries = []
    for row in annotations:
        if row["activity"] not in EXERCISES:
            continue
        original = {"start": row["start_frame"], "end": row["end_frame"]}
        candidate = central_candidate(original["start"], original["end"], window_frames)
        entries.append({
            "id": f"{session}-row{row['csv_record']:03d}", "session": session,
            "exercise": row["activity"], "source_csv_record": row["csv_record"],
            "original_frames": original, "original_repetitions": row["repetitions"],
            "candidate_video_frames": candidate, "revised_video_frames": None,
            "revision_justification": None,
            "selection_is_complete_series": False, "selection_repetitions": None,
            "status": "pending_human", "usable_for_pose": False,
            "assessment": "candidate_interior" if candidate else "needs_review",
            "justification": (
                "Janela central parcial sugerida geometricamente; classe e fronteiras exigem decisão humana."
                if candidate else "Intervalo curto demais para sugerir esta janela com margem; exige revisão."
            ),
            "assistant_observation": None,
            "human_review": {"reviewer": None, "reviewed_at": None, "reason": None},
            "evidence": {},
        })
    result = {
        "schema_version": 1, "session": session,
        "purpose": "Partial interior examples only; no full-series repetition targets.",
        "video_frame_convention": "zero_based_inclusive",
        "sources": {"video": video, "labels": labels},
        "mapping": {"status": "unresolved", "csv_origin": None, "offset_frames": None, "scale": None,
                    "inspection_hypothesis": "Identity used only to locate inspection neighborhoods; not calibrated."},
        "protocol": {"window_frames": window_frames, "context_frames": context_frames, "step_frames": step_frames},
        "entries": entries,
    }
    validate_manifest(result)
    return result


def validate_manifest(manifest):
    require(isinstance(manifest, dict) and manifest.get("schema_version") == 1, "Versão de manifesto inválida.")
    session = manifest.get("session")
    require(isinstance(session, str) and re.fullmatch(r"[A-Za-z0-9_-]+", session), "Sessão inválida.")
    require(manifest.get("video_frame_convention") == "zero_based_inclusive", "Convenção de frames inválida.")
    sources = manifest.get("sources", {})
    require(isinstance(sources, dict) and isinstance(sources.get("video"), dict)
            and isinstance(sources.get("labels"), dict), "Fontes obrigatórias.")
    video, labels = sources["video"], sources["labels"]
    for source in (video, labels):
        relative_path(source.get("path"))
        require(isinstance(source.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", source["sha256"]),
                "SHA-256 da fonte inválido.")
    require(isinstance(video.get("md5"), str) and re.fullmatch(r"[0-9a-f]{32}", video["md5"]), "MD5 inválido.")
    count, fps = video.get("frame_count"), video.get("fps")
    require(type(count) is int and count > 0, "Quantidade de frames inválida.")
    require(type(fps) in (int, float) and math.isfinite(fps) and fps > 0, "FPS inválido.")
    mapping = manifest.get("mapping", {})
    require(isinstance(mapping, dict), "Mapeamento inválido.")
    require(all(key in mapping for key in ("csv_origin", "offset_frames", "scale")) and mapping.get("status") == "unresolved"
            and all(mapping.get(key) is None for key in ("csv_origin", "offset_frames", "scale")),
            "Esta versão não admite correção global sem calibração independente.")
    protocol = manifest.get("protocol", {})
    require(isinstance(protocol, dict), "Protocolo inválido.")
    for key in ("window_frames", "context_frames", "step_frames"):
        require(type(protocol.get(key)) is int and protocol[key] > 0, f"Protocolo inválido: {key}.")
    entries = manifest.get("entries")
    require(isinstance(entries, list) and len(entries) > 0, "Manifesto sem entradas.")
    ids, records = set(), set()
    for item in entries:
        require(isinstance(item, dict), "Entrada inválida.")
        require(all(key in item for key in ("candidate_video_frames", "revised_video_frames", "selection_repetitions")),
                "Campos explícitos de seleção obrigatórios.")
        identity, record = item.get("id"), item.get("source_csv_record")
        require(isinstance(identity, str) and re.fullmatch(r"[A-Za-z0-9_-]+", identity) and identity not in ids, "ID inválido ou duplicado.")
        require(type(record) is int and record > 0 and record not in records, "Registro CSV inválido/duplicado.")
        ids.add(identity)
        records.add(record)
        require(item.get("session") == session and item.get("exercise") in EXERCISES, "Sessão/exercício inválido.")
        start, end = frame_interval(item.get("original_frames"))
        require(type(item.get("original_repetitions")) is int and item["original_repetitions"] >= 0,
                "Contagem original inválida.")
        candidate, revised = item.get("candidate_video_frames"), item.get("revised_video_frames")
        if candidate is not None:
            first, last = frame_interval(candidate, count)
            require(start <= first <= last <= end and last-first+1 < end-start+1,
                    "Candidato deve ser um trecho parcial interno, sem corrigir o CSV.")
        if revised is not None:
            first, last = frame_interval(revised, count)
            require(last-first+1 < end-start+1, "Esta versão admite somente seleções parciais.")
            require(item.get("status") == "approved_human" and bool(str(item.get("revision_justification") or "").strip()),
                    "Frames revisados exigem aprovação humana e justificativa explícita.")
        require(item.get("selection_is_complete_series") is False and item.get("selection_repetitions") is None,
                "Trecho parcial não pode herdar contagem nem ser declarado série completa.")
        require(item.get("status") in STATUSES and item.get("assessment") in ASSESSMENTS, "Status/avaliação inválido.")
        require(isinstance(item.get("justification"), str) and item["justification"].strip(), "Justificativa obrigatória.")
        approved = item["status"] == "approved_human"
        require(item.get("usable_for_pose") is approved, "Uso para pose incompatível com decisão humana.")
        human = item.get("human_review")
        require(isinstance(human, dict), "Registro de revisão humana obrigatório.")
        if item["status"] != "pending_human":
            for key in ("reviewer", "reviewed_at", "reason"):
                require(isinstance(human.get(key), str) and human[key].strip(), "Decisão exige revisor, data e motivo.")
            try:
                reviewed_at = datetime.fromisoformat(human["reviewed_at"].replace("Z", "+00:00"))
            except ValueError as error:
                raise ValueError("Data de revisão inválida.") from error
            require(reviewed_at.utcoffset() is not None, "Data de revisão deve conter fuso horário.")
        if approved:
            require((revised or candidate) is not None and item["assessment"] == "reliable_interior",
                    "Aprovação exige trecho definido e avaliação humana de interior confiável.")
        if item["assessment"] == "reliable_interior":
            require(approved, "Interior confiável exige aprovação humana explícita.")
        require(isinstance(item.get("evidence"), dict), "Evidências devem ser um objeto.")
        for path in item["evidence"].values():
            relative_path(path)
    return {
        "entries": len(entries),
        "pending_human": sum(item["status"] == "pending_human" for item in entries),
        "approved_human": sum(item["status"] == "approved_human" for item in entries),
        "rejected_human": sum(item["status"] == "rejected_human" for item in entries),
        "candidates": sum(item["candidate_video_frames"] is not None for item in entries),
    }


def validate_annotations(manifest, annotations):
    validate_manifest(manifest)
    expected = {row["csv_record"]: row for row in annotations if row["activity"] in EXERCISES}
    require(set(expected) == {item["source_csv_record"] for item in manifest["entries"]},
            "Entradas não cobrem exatamente os registros alvo do CSV.")
    for item in manifest["entries"]:
        row = expected[item["source_csv_record"]]
        require(item["exercise"] == row["activity"] and item["original_frames"] == {
            "start": row["start_frame"], "end": row["end_frame"]}
            and item["original_repetitions"] == row["repetitions"], "Anotação original diverge do CSV.")


def approved_segments(manifest):
    """A porta para a etapa de pose permanece fechada enquanto todos estiverem pendentes."""
    validate_manifest(manifest)
    return [{"id": item["id"], "session": item["session"], "exercise": item["exercise"],
             "video_frames": item["revised_video_frames"] or item["candidate_video_frames"],
             "repetitions": None}
            for item in manifest["entries"] if item["status"] == "approved_human"]

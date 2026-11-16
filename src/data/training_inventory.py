"""Inventário e seleção por participante: somente rótulos, bytes e proveniência."""

import ast
import csv
from itertools import combinations
import re

CLASSES = ("squats", "bicep_curls", "jumping_jacks")


def participant_mapping(notebook):
    text = "\n".join("".join(c.get("source", [])) for c in notebook["cells"])
    match = re.search(r"Workout-Participant ID mapping:\s*```\s*(\{.*?\})\s*```", text, re.S)
    if not match: raise ValueError("Mapeamento oficial não encontrado no notebook.")
    mapping = ast.literal_eval(match.group(1))
    if set(mapping) != {f"w{i:02d}" for i in range(21)} or any(type(p) is not int or p < 0 for p in mapping.values()):
        raise ValueError("Mapeamento de sessões/participantes inesperado.")
    return mapping


def session_inventory(root, zenodo, mapping):
    result = []
    videos = {f["key"]: f for f in zenodo["files"]}
    for session in sorted(mapping):
        labels = root / f"data/raw/mm-fit/{session}/{session}_labels.csv"
        rows = []
        with labels.open(encoding="utf-8-sig", newline="") as stream:
            for record, row in enumerate(csv.reader(stream), 1):
                if not row: continue
                if len(row) != 4: raise ValueError("Esquema CSV inesperado.")
                start, end, reps = map(int, row[:3])
                if not 0 <= start <= end or reps < 0: raise ValueError("Anotação inválida.")
                rows.append({"csv_record": record, "start_frame": start, "end_frame": end,
                             "repetitions": reps, "activity": row[3]})
        video = videos[f"{session}_rgb.mp4"]
        result.append({"session": session, "participant_id": mapping[session], "series_count": len(rows),
                       "series_by_class": {c: sum(r["activity"] == c for r in rows) for c in CLASSES},
                       "all_series_by_class": {c: sum(r["activity"] == c for r in rows) for c in sorted({r["activity"] for r in rows})},
                       "labels_path": labels.relative_to(root).as_posix(), "annotations": rows,
                       "video_name": video["key"], "video_size_bytes": int(video["size"]),
                       "video_checksum": video["checksum"], "video_url": video["links"]["self"]})
    return result


def select_sessions(inventory, existing_sessions, budget):
    """Um vídeo por pessoa nova; maximiza pessoas, cobertura por pessoa e então reduz bytes."""
    existing = [s for s in inventory if s["session"] in existing_sessions]
    covered = {s["participant_id"] for s in existing}
    representatives = []
    for person in sorted({s["participant_id"] for s in inventory} - covered):
        options = [s for s in inventory if s["participant_id"] == person]
        best_coverage = max(sum(s["series_by_class"][c] > 0 for c in CLASSES) for s in options)
        options = [s for s in options if sum(s["series_by_class"][c] > 0 for c in CLASSES) == best_coverage]
        representatives.append(min(options, key=lambda s: (s["video_size_bytes"], s["session"])))
    best, score = [], (-1, -1, -1, 0)
    for size in range(len(representatives) + 1):
        for subset in combinations(representatives, size):
            cost = sum(s["video_size_bytes"] for s in subset)
            if cost > budget: continue
            current = (len(subset), sum(all(s["series_by_class"][c] for c in CLASSES) for s in subset),
                       sum(s["series_by_class"][c] > 0 for s in subset for c in CLASSES), -cost)
            if current > score: best, score = list(subset), current
    return {"selected_sessions": [s["session"] for s in sorted(best, key=lambda s: s["session"])],
            "additional_video_bytes": sum(s["video_size_bytes"] for s in best),
            "existing_sessions": sorted(existing_sessions), "additional_participants": sorted(s["participant_id"] for s in best),
            "objective": "maximize distinct new participants, then complete three-class participant coverage, then class coverage, then minimize bytes",
            "one_representative_per_new_participant": True, "selection_budget_bytes": budget}


def proposed_split(sessions):
    people = {s["participant_id"] for s in sessions}
    if not {5, 6, 7, 9} <= people: raise ValueError("A proposta pré-definida requer participantes 5/6/7/9.")
    split = {"train": sorted(people - {6, 7, 9}), "validation": [6], "test": [7, 9]}
    if any(set(split[a]) & set(split[b]) for a, b in combinations(split, 2)):
        raise ValueError("Participante presente em mais de uma divisão.")
    return {"participants": split, "session_split": {s["session"]: next(k for k, v in split.items() if s["participant_id"] in v) for s in sessions},
            "reason": "Groups fixed before new-cohort features or classifier evaluation; w16 already informed feature design and stays in training. All sessions of one person stay together. Participant 8 lacks jumping jacks and stays in training.",
            "status": "proposal_pending_human_data_review; no classifier fitted"}

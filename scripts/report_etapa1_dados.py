"""Gera controle de qualidade, página local de revisão e relatório da Etapa 1."""

from argparse import ArgumentParser
from collections import Counter
import csv
from html import escape
import json
from pathlib import Path
import sys

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from scripts.download_mendeley_v2 import checked_path, publish, publish_json
from scripts.extract_mmfit_test_reserved import (
    FPS, LONG_SIDE, MODEL_SHA256, OUTPUT as MM_OUTPUT, RESERVED, input_path,
)
from scripts.prepare_mendeley_v2 import OUTPUT, RAW, cache_paths, capture_video, frozen_jobs, write_csv

QUALITY = ("pose_fraction", "median_visibility_12", "full_body_fraction")
FLOOR = .8
VIEWS = ("front", "side", "diagonal")


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def mmfit_receipts(root):
    rows = []
    for workout, participant in zip(RESERVED, (4, 7, 9), strict=True):
        filename = checked_path(root, (MM_OUTPUT / "landmarks" / f"{workout}.npz").as_posix())
        source = input_path(root, workout, "rgb.mp4")
        with capture_video(source) as capture, np.load(filename, allow_pickle=False) as data:
            count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
            source_fps = capture.get(cv2.CAP_PROP_FPS)
            frames = data["frame_index"]
            timestamps = data["timestamp_msec_raw"]
            stat = source.stat()
            if (count <= 0 or not 29.99 <= source_fps <= 30.01 or int(data["fps"]) != FPS
                    or int(data["long_side"]) != LONG_SIDE or str(data["model_sha256"]) != MODEL_SHA256
                    or str(data["workout"]) != workout or int(data["source_bytes"]) != stat.st_size
                    or int(data["source_mtime_ns"]) != stat.st_mtime_ns
                    or not np.array_equal(frames, np.arange(count))
                    or not np.array_equal(timestamps, frames * 1000 / FPS)):
                raise ValueError(f"Contagem ou proveniência inválida no cache reservado {workout}.")
            rows.append(dict(workout=workout, participant=participant, frames=count, duration_seconds=count/FPS,
                             extraction_seconds=float(data["extraction_seconds"]), width=int(data["width"]),
                             height=int(data["height"]), cache_bytes=filename.stat().st_size,
                             model_sha256=MODEL_SHA256, source_bytes=stat.st_size))
    return rows


def collected(root):
    inventory = {r["path"]: r for r in read_rows(root / OUTPUT / "inventory.csv")}
    jobs = frozen_jobs(root)
    if set(inventory) != {r["path"] for r in jobs}:
        raise ValueError("O inventário e o catálogo possuem caminhos diferentes.")
    rows, missing = [], []
    for row in jobs:
        pose, metadata = cache_paths(root, row)
        if not pose.is_file() or not metadata.is_file():
            missing.append(row["path"])
            continue
        info = json.loads(metadata.read_bytes())
        status = "reservado" if row["split"] == "test" else "medido"
        original = inventory[row["path"]]
        if (any(info[k] != row[k] for k in ("path", "subject_id", "split", "exercise", "crc32"))
                or info["quality_status"] != status or info["model_sha256"] != MODEL_SHA256
                or info["source_sha256"] != original["sha256"] or info["frames_decoded"] <= 0
                or (original["frames_reported"] and info["frames_decoded"] != int(original["frames_reported"]))
                or (status == "reservado" and any(field in info for field in QUALITY))
                or (status == "medido" and not all(field in info for field in QUALITY))):
            raise ValueError(f"Recibo de pose divergente: {row['path']}")
        rows.append(info)
    return inventory, rows, missing


def qscore(row):
    return min(row[key] if row[key] is not None else 0.0 for key in QUALITY)


def selection(rows):
    candidates = {}
    for row in rows:
        if row["split"] == "test":
            continue
        key = row["subject_id"], row["exercise"]
        order = (VIEWS.index(row["view"]), qscore(row), row["path"])
        if key not in candidates or order < candidates[key][0]:
            candidates[key] = order, row
    return sorted((value[1] for value in candidates.values()),
                  key=lambda row: (qscore(row), row["subject_id"], row["exercise"]))


def overlay(frame, detected, landmarks, edges):
    h, w = frame.shape[:2]
    ratio = min(1, 420 / max(w, h))
    width, height = round(w * ratio), round(h * ratio)
    image = cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)
    if not detected:
        return image
    visible = ((landmarks[:, :2] >= 0) & (landmarks[:, :2] <= 1)).all(axis=1) & (landmarks[:, 3] >= .5)
    points = {i: (round(float(landmarks[i, 0]) * (width - 1)), round(float(landmarks[i, 1]) * (height - 1)))
              for i in np.flatnonzero(visible)}
    for a, b in edges:
        if a in points and b in points:
            cv2.line(image, points[a], points[b], (95, 236, 100), 2, cv2.LINE_AA)
    for point in points.values():
        cv2.circle(image, point, 2, (40, 227, 255), -1, cv2.LINE_AA)
    return image


def previews(root, row, output, edges):
    if row["split"] not in ("train", "validation"):
        raise ValueError("Somente treino e validação podem gerar miniaturas.")
    video = checked_path(root / RAW, row["path"])
    pose = checked_path(root, row["pose_path"])
    prefix = f"{row['subject_id']}-{row['exercise']}-{row['form']}-{row['view']}"
    images = []
    with np.load(pose, allow_pickle=False) as data, capture_video(video) as capture:
        if str(data["split"]) != row["split"] or str(data["video_path"]) != row["path"]:
            raise ValueError("Cache de miniatura diverge da divisão congelada.")
        pts = data["timestamp_msec_raw"]
        lm, detected = data["landmarks"], data["pose_detected"]
        for percent in (25, 50, 75):
            index = int(np.argmin(abs(pts - (pts[0] + (pts[-1] - pts[0]) * percent / 100))))
            name = f"{prefix}-{percent}.jpg"
            target = output / "images" / name
            if not target.is_file():
                if not capture.set(cv2.CAP_PROP_POS_FRAMES, index):
                    raise ValueError(f"Busca do quadro {index} falhou em {video.name}.")
                ok, frame = capture.read()
                if not ok or abs(capture.get(cv2.CAP_PROP_POS_FRAMES) - index - 1) > .1:
                    raise ValueError(f"Miniatura fora do quadro {index} em {video.name}.")
                image = overlay(frame, detected[index], lm[index], edges)
                ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 78])
                if not ok:
                    raise ValueError(f"Falha ao codificar miniatura em {video.name}.")
                publish(target, encoded.tobytes())
            state = "pose detectada" if detected[index] else "pose ausente"
            images.append(f'<figure><img src="images/{escape(name)}" alt="{percent}% do vídeo, {state}" '
                          f'loading="lazy"><figcaption>{percent}% · {state}</figcaption></figure>')
    return "".join(images)


def pct(value):
    return "n/d" if value is None else f"{100 * value:.1f}%".replace(".", ",")


def publish_text(path, text):
    if path.exists():
        if path.read_text(encoding="utf-8") != text:
            raise ValueError(f"Saída existente diverge dos recibos: {path}")
    else:
        publish(path, text.encode("utf-8"))


def review(root, rows, output):
    from mediapipe.tasks.python.vision import PoseLandmarksConnections

    edges = [(c.start, c.end) for c in PoseLandmarksConnections.POSE_LANDMARKS]
    (output / "images").mkdir(parents=True, exist_ok=True)
    chosen = selection(rows)
    cards = []
    for row in chosen:
        label = f"{row['subject_id']} · {row['exercise']}"
        state = "Atenção" if qscore(row) < FLOOR else "Revisar"
        metrics = " · ".join(f"{name} {pct(row[key])}"
                             for name, key in zip(("Pose", "Visibilidade", "Corpo inteiro"), QUALITY, strict=True))
        images = previews(root, row, output, edges)
        cards.append(f'<article><header><h2>{escape(label)}</h2><span>{state}</span></header>'
                     f'<p>{escape(row["split"])} · {escape(row["form"])} · {escape(row["view"])}</p>'
                     f'<p>{metrics}</p><div class="frames">{images}</div></article>')
    html = """<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Revisão de poses Mendeley</title>
<style>
:root{color-scheme:dark;background:#111722;color:#e9edf4;font:16px system-ui,sans-serif}
body{max-width:1220px;margin:auto;padding:24px}
h1{font-size:clamp(1.7rem,4vw,2.6rem);margin-bottom:.4rem}
p{color:#bfc9d8}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,470px),1fr));gap:16px}
article{background:#1d2737;border:1px solid #354359;border-radius:12px;padding:14px}
article header{display:flex;align-items:baseline;justify-content:space-between;gap:8px}
h2{font-size:1.05rem;margin:0}
article p{font-size:.85rem;margin:.4em 0}
span{font-size:.8rem;color:#f0cf82}
.frames{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}
figure{margin:0}
img{display:block;width:100%;height:180px;object-fit:contain;background:#0c1019;border-radius:6px}
figcaption{font-size:.73rem;color:#bfc9d8;padding:.3em 0}
</style>
<h1>Revisão de poses Mendeley</h1>
<p>Comece pelos cartões Atenção. Confira enquadramento, tornozelos e se o esqueleto acompanha a pessoa.
Registre o ID, o exercício e o quadro em que houver erro.</p>
<p>Treino e validação · três instantes por vídeo · vista frontal quando disponível.</p>
<main>""" + "\n".join(cards) + "</main></html>\n"
    publish_text(output / "index.html", html)
    return len(chosen)


def number(value):
    return f"{value:,}".replace(",", ".")


def decimal(value, places=1):
    return f"{value:.{places}f}".replace(".", ",")


def render(root, inventory, rows, mm, cards):
    split = json.loads((root / OUTPUT / "split.json").read_bytes())
    grouped = Counter((r["exercise"], r["view"], r["form"]) for r in inventory.values())
    people = Counter(r["subject_id"] for r in inventory.values())
    by_split = Counter(r["split"] for r in inventory.values())
    eligible = [r for r in rows if r["split"] != "test"]
    low = sum(qscore(r) < FLOOR for r in eligible)
    values = {k: [r[k] for r in eligible if r[k] is not None] for k in QUALITY}
    medians = {k: pct(float(np.median(items)) if items else None) for k, items in values.items()}
    exercises = []
    for exercise in sorted({r["exercise"] for r in inventory.values()}):
        counts = [grouped[exercise, view, form] for view in VIEWS for form in ("good", "bad")]
        exercises.append(f"| {exercise} | " + " | ".join(map(str, (*counts, sum(counts)))) + " |")
    roles = {person: role for role in ("train", "validation", "test") for person in split[role]}
    combinations = {(r["subject_id"], r["exercise"]) for r in inventory.values()}
    categories = {r["exercise"] for r in inventory.values()}
    absent = len(people) * len(categories) - len(combinations)
    mm_rows = [
        f"| {r['workout']} | {r['participant']} | {number(r['frames'])} | "
        f"{decimal(r['duration_seconds']/60, 2)} | {decimal(r['extraction_seconds']/60, 2)} |"
        for r in mm
    ]
    mm_frames = sum(r["frames"] for r in mm)
    mm_minutes = sum(r["duration_seconds"] for r in mm) / 60
    mm_extraction = sum(r["extraction_seconds"] for r in mm) / 60
    gb = sum(int(r["size_bytes"]) for r in inventory.values()) / 1e9
    fps_counts = Counter(round(float(r["fps"]), 3) for r in inventory.values())
    fps_summary = ", ".join(f"{x:g} FPS ({n})" for x, n in sorted(fps_counts.items()))
    rotations = sum(float(r["rotation_degrees"]) % 360 != 0 for r in inventory.values())
    mendeley_frames = sum(r["frames_decoded"] for r in rows)
    mendeley_minutes = sum(r["duration_seconds"] for r in rows) / 60
    mendeley_hours = sum(r["extraction_seconds"] for r in rows) / 3600
    return "\n".join([
        "# Etapa 1 · dados para RF v2 e CNN v2", "",
        "## Por que ampliar os dados", "",
        "O MM-Fit tem dez pessoas, das quais cinco entraram no treino. No teste histórico de 82 janelas,",
        "os F1 macro ficaram próximos. O RF obteve 0,96, a CNN 0,95 e o RF com janelas sobrepostas 0,96.",
        "A Etapa 1 prepara mais pessoas e um teste maior para a comparação posterior.", "",
        "## MM-Fit reservado", "",
        "| Treino | Participante | Quadros | Vídeo (min) | Extração (min) |",
        "|---|---:|---:|---:|---:|", *mm_rows,
        f"| **Total** | **3** | **{number(mm_frames)}** | **{decimal(mm_minutes, 2)}** | **{decimal(mm_extraction, 2)}** |",
        "", "Os três caches foram conferidos contra o total de quadros e a duração nominal dos vídeos.",
        "A área `data/processed/test_reserved/mmfit_full/` é de uso exclusivo da fase test da Etapa 2.", "",
        "## Mendeley V2", "",
        "As gravações usam smartphones em academia, com vistas frontal, lateral e diagonal.",
        "Cada vídeo é de um exercício e recebe rótulo de forma. A rosca é alternada com halteres",
        "e o agachamento usa o peso corporal. Os sete exercícios do Mendeley abrangem",
        "agachamento, rosca, flexão, remada, desenvolvimento, tríceps e flexão lateral.",
        "Polichinelo e rótulos de repetições vêm do MM-Fit para a Etapa 2.", "",
        "Duddela Sai Prashanth, Priya Kamath, Rakshith Bhandary, S Ashlesh Pai, Pratham PN, Advith P e Abhishek",
        "Mashetty (2026). *A Multi-View Raw Video Dataset of Seven Fitness Exercises with Good/Bad Form Labels*.",
        "Mendeley Data V2, DOI 10.17632/kgbb3yn47p.2, CC BY 4.0. [Registro oficial](https://data.mendeley.com/datasets/kgbb3yn47p/2)", "",
        f"O layout por pessoa contém **{number(len(inventory))} vídeos**, **{len(people)} pessoas** e **{decimal(gb, 3)} GB** de MP4.",
        "Cada recibo foi conferido com o membro, tamanho e CRC do ZIP, além do SHA-256 local do arquivo.", "",
        "| Exercício | Frente boa | Frente ruim | Lado boa | Lado ruim | Diagonal boa | Diagonal ruim | Total |",
        "|---|---:|---:|---:|---:|---:|---:|---:|", *exercises, "",
        f"O catálogo tem {len(combinations)} combinações de pessoa e exercício. Faltam vídeos em {absent} combinações.", "",
        "A divisão foi congelada antes da pose com os IDs ordenados e `numpy.random.default_rng(42)`.", "",
        "| Grupo | Pessoas | Vídeos |", "|---|---:|---:|",
        *(f"| {name} | {len(split[key])} | {by_split[key]} |"
          for key, name in (("train", "Treino"), ("validation", "Validação"), ("test", "Teste"))), "",
        "<details><summary>Contagem por pessoa</summary>", "",
        "| ID | Grupo | Vídeos |", "|---|---|---:|",
        *(f"| {person} | {roles[person]} | {count} |" for person, count in sorted(people.items())),
        "", "</details>", "",
        "## Extração e qualidade", "",
        "PoseLandmarker Full float16 oficial em CPU, modo VIDEO, uma pose, lado maior de 960 px.",
        "O rastreador mantém o estado de um quadro ao seguinte dentro de cada vídeo. A execução",
        "começou com três extratores MM-Fit e até três Mendeley em BELOW_NORMAL, sob limite de seis.",
        "As vagas do MM-Fit passam ao Mendeley conforme os caches fecham. Abaixo de 1 GiB de RAM",
        "livre, as novas tarefas Mendeley aguardam conforme o limite reduzido.", "",
        f"A rotação de exibição consta em {rotations} MP4. O FPS médio por arquivo foi {fps_summary}.",
        "O OpenCV aplica a rotação de exibição. Cada pose guarda o PTS original em milissegundos.",
        "O relógio do detector começa no primeiro PTS e corrige colisões de arredondamento.",
        "A Etapa 2 aplica a grade de 30 Hz do produto com quadros próximos, interpolação e lacunas.",
        "O produto calcula o FPS efetivo pela mediana dos intervalos entre PTS, com mínimo de 15 FPS.", "",
        f"Foram extraídos **{number(len(rows))} vídeos Mendeley** e **{number(mendeley_frames)} quadros**.",
        f"Os vídeos somam **{decimal(mendeley_minutes)} min** e a extração somou **{decimal(mendeley_hours, 2)} h** entre os processos.", "",
        "| Indicador em treino e validação | Mediana por vídeo |", "|---|---:|",
        f"| Quadros com pose | {medians['pose_fraction']} |",
        f"| Visibilidade das 12 articulações | {medians['median_visibility_12']} |",
        f"| Corpo inteiro com tornozelos visíveis | {medians['full_body_fraction']} |", "",
        f"`quality.csv` sinaliza {low} de {len(eligible)} vídeos com algum indicador abaixo de 80%.",
        "A fração de corpo inteiro exige cabeça, braços, quadris, pernas e pés dentro do quadro,",
        "com visibilidade de pelo menos 0,5 nos dois tornozelos. As linhas de teste ficam com status",
        "reservado e campos de qualidade em branco.", "",
        "## Conferência humana em cerca de dez minutos", "",
        f"Abra `data/processed/mendeley_v2/review/index.html`. A página reúne {cards} cartões de",
        "treino e validação, um por combinação disponível de pessoa e exercício, na vista frontal quando disponível.",
        "Comece pelos cartões Atenção. Compare as três miniaturas e confira se o esqueleto acompanha",
        "a pessoa e se pés e tornozelos aparecem. Anote ID, exercício, vista e instante para revisar",
        "antes da Etapa 2. As pessoas de teste ficam na área reservada.", "",
    ])


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--preview", action="store_true")
    args = parser.parse_args()
    root = args.data_root.resolve()
    cv2.setNumThreads(1)
    inventory, rows, missing = collected(root)
    folder = root / OUTPUT
    if args.preview:
        cards = review(root, rows, folder / "review-preview")
        print(f"Prévia local com {cards} cartões.", flush=True)
        return
    if missing:
        raise ValueError(f"{len(missing)} caches Mendeley pendentes ou com erro. Primeiro: {missing[0]}")
    mm = mmfit_receipts(root)
    mm_manifest = root / MM_OUTPUT / "inventory.json"
    if not mm_manifest.exists():
        publish_json(mm_manifest, mm)
    quality_path = folder / "quality.csv"
    if not quality_path.exists():
        write_csv(quality_path, ("subject_id", "path", "split", "quality_status", *QUALITY),
                  [dict(row, quality_status="atenção") if row["split"] != "test" and qscore(row) < FLOOR
                   else row for row in rows])
    cards = review(root, rows, folder / "review")
    publish_text(REPO / "docs/reports/etapa1_dados_v2.md", render(root, inventory, rows, mm, cards))
    print(f"Relatório, qualidade e {cards} cartões prontos.", flush=True)


if __name__ == "__main__":
    main()

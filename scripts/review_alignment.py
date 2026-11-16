"""Materiais locais de revisão; não detecta exercícios nem aprova seleções."""

import argparse
import hashlib
from html import escape
import json
import math
import os
from pathlib import Path
import sys
from urllib.parse import quote

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np

from scripts.inspect_dataset import inspect_csv
from scripts.inspect_video import inspect_video, open_video, read_frame, sample_indices
from src.data.selection import approved_segments, build_manifest, require, validate_annotations, validate_manifest


def hashes(path):
    md5, sha256 = hashlib.md5(), hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            md5.update(block)
            sha256.update(block)
    return {"md5": md5.hexdigest(), "sha256": sha256.hexdigest()}


def project_path(root, path):
    resolved = (root / path).resolve()
    require(resolved.is_relative_to(root.resolve()), "Caminho fora do projeto.")
    return resolved


def new_output(root, path):
    resolved = project_path(root, path)
    require(not resolved.is_relative_to((root / "data/raw").resolve()), "Saídas não pertencem a data/raw.")
    require(not resolved.exists(), f"Saída já existe; preservar revisão anterior: {resolved}")
    return resolved


def load_annotations(path):
    report = inspect_csv(path, mmfit_labels=True, preview_rows=10000)
    require(report["target_set_count"] == len(report["target_preview"]), "Prévia incompleta do CSV.")
    return report["target_preview"]


def boundary_indices(anchor, context, step, frame_count):
    require(all(type(value) is int for value in (anchor, context, step, frame_count)), "Parâmetros devem ser inteiros.")
    require(0 <= anchor < frame_count and context > 0 and step > 0, "Fronteira/protocolo fora dos limites.")
    values = {*range(anchor-context, anchor+context+1, step), anchor-1, anchor, anchor+1}
    return sorted(index for index in values if 0 <= index < frame_count)


def review_groups(entry, protocol, frame_count):
    start, end = entry["original_frames"]["start"], entry["original_frames"]["end"]
    groups = {
        "start_boundary": boundary_indices(start, protocol["context_frames"], protocol["step_frames"], frame_count),
        "original_interior": sample_indices(start, end),
        "end_boundary": boundary_indices(end, protocol["context_frames"], protocol["step_frames"], frame_count),
    }
    if entry["candidate_video_frames"]:
        candidate = entry["candidate_video_frames"]
        groups["candidate_interior"] = sample_indices(candidate["start"], candidate["end"])
    return groups


def write_sheet(path, indices, tiles, title, *, tile_width=224, columns=6, anchor=None):
    height = next(iter(tiles.values()))[0].shape[0]
    rows = math.ceil(len(indices) / columns)
    sheet = np.full((44 + rows*(height+30), columns*tile_width, 3), 245, dtype=np.uint8)
    cv2.putText(sheet, title, (6, 27), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (0, 0, 0), 1)
    for position, index in enumerate(indices):
        image, info = tiles[index]
        x, y = position % columns * tile_width, 44 + position // columns * (height+30)
        sheet[y:y+height, x:x+tile_width] = image
        delta = f" ({index-anchor:+d})" if anchor is not None else ""
        cv2.putText(sheet, f"{index}{delta} | {info['timestamp_msec_reported']/1000:.2f}s", (x+3, y+height+20), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 0), 1)
    require(cv2.imwrite(str(path), sheet), "Falha ao salvar folha de revisão.")


def prepare(root, video_path, labels_path, output, manifest_path, *, session, window_seconds=4, context_seconds=4, step_frames=15, tile_width=224, expected_md5=None):
    output, manifest_path = new_output(root, output), new_output(root, manifest_path)
    video_path, labels_path = project_path(root, video_path), project_path(root, labels_path)
    require(math.isfinite(window_seconds) and window_seconds > 0 and math.isfinite(context_seconds) and context_seconds > 0,
            "Janela e contexto devem ser positivos.")
    require(type(step_frames) is int and step_frames > 0 and 64 <= tile_width <= 640, "Passo/largura inválidos.")
    metadata = inspect_video(video_path)
    video_hashes, label_hashes = hashes(video_path), hashes(labels_path)
    if expected_md5:
        require(video_hashes["md5"] == expected_md5, "Vídeo diverge do MD5 esperado.")
    video = {"path": video_path.relative_to(root).as_posix(), **video_hashes,
             "size_bytes": video_path.stat().st_size, "fps": metadata["fps_reported"],
             "frame_count": metadata["frame_count_reported"], "width": metadata["width"], "height": metadata["height"]}
    labels = {"path": labels_path.relative_to(root).as_posix(), "sha256": label_hashes["sha256"]}
    annotations = load_annotations(labels_path)
    manifest = build_manifest(session, video, labels, annotations,
                              window_frames=max(1, round(window_seconds*video["fps"])),
                              context_frames=max(1, round(context_seconds*video["fps"])), step_frames=step_frames)
    plans = {item["id"]: review_groups(item, manifest["protocol"], video["frame_count"]) for item in manifest["entries"]}
    indices = sorted({index for groups in plans.values() for group in groups.values() for index in group})
    tiles = {}
    with open_video(video_path) as capture:
        for number, index in enumerate(indices, 1):
            frame, info = read_frame(capture, index)
            height = round(tile_width*frame.shape[0]/frame.shape[1])
            tiles[index] = (cv2.resize(frame, (tile_width, height)), info)
            if number % 50 == 0:
                print(f"Review frames {number}/{len(indices)}", file=sys.stderr, flush=True)
    output.mkdir(parents=True, exist_ok=False)
    for item in manifest["entries"]:
        for group, group_indices in plans[item["id"]].items():
            destination = output / f"{item['id']}_{group}.jpg"
            anchor = item["original_frames"]["start"] if group == "start_boundary" else item["original_frames"]["end"] if group == "end_boundary" else None
            write_sheet(destination, group_indices, tiles,
                        f"{item['id']} {item['exercise']} | {group} | PENDING HUMAN", tile_width=tile_width, anchor=anchor)
            item["evidence"][group] = destination.relative_to(root).as_posix()
    sample_log = {"inspection_mapping": "identity hypothesis, no temporal correction", "samples": [tiles[index][1] for index in indices]}
    (output / "review_samples.json").write_text(json.dumps(sample_log, indent=2)+"\n", encoding="utf-8")
    validate_annotations(manifest, annotations)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    return manifest


def validate_sources(manifest, root):
    summary = validate_manifest(manifest)
    video, labels = manifest["sources"]["video"], manifest["sources"]["labels"]
    video_path, labels_path = project_path(root, video["path"]), project_path(root, labels["path"])
    observed = hashes(video_path)
    require(observed["md5"] == video["md5"] and observed["sha256"] == video["sha256"], "Hash do vídeo divergente.")
    require(hashes(labels_path)["sha256"] == labels["sha256"], "Hash do CSV divergente.")
    metadata = inspect_video(video_path)
    require(metadata["frame_count_reported"] == video["frame_count"] and metadata["fps_reported"] == video["fps"],
            "Metadados do manifesto divergem do vídeo.")
    validate_annotations(manifest, load_annotations(labels_path))
    for entry in manifest["entries"]:
        for path in entry["evidence"].values():
            require(project_path(root, path).is_file(), "Material de revisão ausente.")
    return {**summary, "sources_verified": True, "approved_segments": approved_segments(manifest)}


def render_report(manifest, root, destination):
    summary = validate_manifest(manifest)
    destination = new_output(root, destination)
    def link(path):
        return quote(Path(os.path.relpath(project_path(root, path), destination.parent)).as_posix(), safe="/.")
    parts = ["<!doctype html><html lang='pt-BR'><meta charset='utf-8'><title>MM-Fit — revisão temporal w16</title>",
             "<style>body{font:16px system-ui;margin:32px auto;max-width:1150px;padding:0 20px;color:#19232d}img{max-width:100%;height:auto}section{border-top:2px solid #ccd5df;margin-top:30px;padding-top:12px}code{background:#eef2f6;padding:2px 5px}.notice{background:#fff1ca;padding:16px}dt{font-weight:bold}dd{margin-bottom:10px}summary{cursor:pointer;padding:10px;background:#eef2f6}</style>",
             "<h1>Revisão temporal — MM-Fit</h1>",
             f"<p>{summary['entries']} séries · {summary['pending_human']} pendentes · {summary['approved_human']} aprovadas por humano.</p>",
             "<p class='notice'>Amostras e sugestões não são aprovação visual. Os números do CSV localizam bairros de inspeção por hipótese de identidade; não há offset ou escala calibrados. Editar apenas uma cópia versionada do manifesto após revisão humana. Trechos parciais não recebem a contagem de repetições da série.</p>",
             f"<p><a href='{escape(link(manifest['sources']['video']['path']), quote=True)}'>Abrir vídeo original local</a>. Os índices exibidos nas imagens são baseados em zero e inclusivos.</p>"]
    for item in manifest["entries"]:
        original = item["original_frames"]
        parts.extend([f"<section id='{escape(item['id'], quote=True)}'><h2>{escape(item['id'])} — {escape(item['exercise'])}</h2>",
                      f"<dl><dt>CSV original</dt><dd>{original['start']}–{original['end']}; {item['original_repetitions']} repetições na série original.</dd>",
                      f"<dt>Candidato parcial em índices do vídeo</dt><dd>{escape(str(item['candidate_video_frames']))}; repetições da seleção: null.</dd>",
                      f"<dt>Frames revisados</dt><dd>{escape(str(item['revised_video_frames']))}</dd>",
                      f"<dt>Status / avaliação</dt><dd>{escape(item['status'])} / {escape(item['assessment'])}</dd>",
                      f"<dt>Justificativa</dt><dd>{escape(item['justification'])}</dd>",
                      f"<dt>Observação do assistente, sem aprovação humana</dt><dd>{escape(item.get('assistant_observation') or 'Ainda não registrada.')}</dd></dl>"])
        for group, path in item["evidence"].items():
            url = escape(link(path), quote=True)
            parts.append(f"<details open><summary>{escape(group)}</summary><a href='{url}'><img loading='lazy' src='{url}' alt='{escape(item['id']+' '+group, quote=True)}'></a></details>")
        parts.append("</section>")
    parts.append("</html>")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("x", encoding="utf-8") as stream:
        stream.write("\n".join(parts))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("prepare")
    for name in ("video", "labels", "output", "manifest"):
        create.add_argument("--"+name, type=Path, required=True)
    create.add_argument("--session", required=True)
    create.add_argument("--window-seconds", type=float, default=4)
    create.add_argument("--context-seconds", type=float, default=4)
    create.add_argument("--step-frames", type=int, default=15)
    create.add_argument("--tile-width", type=int, default=224)
    create.add_argument("--expected-md5")
    for name in ("validate", "report"):
        command = commands.add_parser(name)
        command.add_argument("--manifest", type=Path, required=True)
        if name == "report":
            command.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    root = args.project_root.resolve()
    try:
        if args.command == "prepare":
            manifest = prepare(root, args.video, args.labels, args.output, args.manifest, session=args.session,
                               window_seconds=args.window_seconds, context_seconds=args.context_seconds,
                               step_frames=args.step_frames, tile_width=args.tile_width, expected_md5=args.expected_md5)
            result = validate_manifest(manifest)
        else:
            manifest = json.loads(project_path(root, args.manifest).read_text(encoding="utf-8"))
            if args.command == "validate":
                result = validate_sources(manifest, root)
            else:
                validate_sources(manifest, root)
                render_report(manifest, root, args.output)
                result = {"report": str(args.output), **validate_manifest(manifest)}
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, cv2.error) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

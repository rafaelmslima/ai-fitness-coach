"""Inspeção local e somente de leitura; não baixa nem transforma dados.

Exemplos (na raiz do projeto):
    python scripts/inspect_dataset.py data/raw
    python scripts/inspect_dataset.py caminho/anotacoes.csv
    python scripts/inspect_dataset.py caminho/anotacoes.csv --mmfit-labels
    python scripts/inspect_dataset.py caminho/poses.npy
"""

from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
import os
from pathlib import Path
import sys
from typing import Sequence

import numpy as np


TARGET_EXERCISES = ("squats", "bicep_curls", "jumping_jacks")
MAX_CSV_BYTES = 10 * 1024 * 1024


def file_metadata(path: Path) -> dict:
    """Consulta tamanho e extensão, sem abrir o conteúdo."""
    if path.is_symlink():
        raise ValueError(f"Links simbólicos não são inspecionados: {path}")
    if not path.is_file():
        raise ValueError(f"Arquivo regular não encontrado: {path}")
    return {
        "path": str(path),
        "extension": path.suffix.lower(),
        "size_bytes": path.stat().st_size,
    }


def _raise_walk_error(error: OSError) -> None:
    raise error


def inventory_directory(path: Path) -> dict:
    """Lista arquivos reais sem seguir links ou abrir vídeos/arquivos compactados."""
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f"Diretório regular não encontrado: {path}")
    files = []
    skipped = []
    for directory, subdirectories, filenames in os.walk(
        path, onerror=_raise_walk_error, followlinks=False
    ):
        base = Path(directory)
        for name in sorted(subdirectories):
            if (base / name).is_symlink():
                skipped.append(str((base / name).relative_to(path)))
        subdirectories[:] = sorted(
            name for name in subdirectories if not (base / name).is_symlink()
        )
        for name in sorted(filenames):
            candidate = base / name
            if candidate.is_symlink():
                skipped.append(str(candidate.relative_to(path)))
                continue
            if name == ".gitkeep":
                continue
            info = file_metadata(candidate)
            info["path"] = candidate.relative_to(path).as_posix()
            files.append(info)
    return {
        "inspection": "inventory",
        "path": str(path),
        "file_count": len(files),
        "total_size_bytes": sum(item["size_bytes"] for item in files),
        "files": files,
        "skipped_symlinks": skipped,
        "note": "Inventário vazio não significa ausência de exercícios no MM-Fit.",
    }


def parse_mmfit_label(row: list[str], record_number: int) -> dict:
    """Valida a ordem confirmada em utils.load_labels do repositório oficial.

    Não infere sessão/participante nem limites de repetições individuais.
    """
    if len(row) != 4:
        raise ValueError(f"Registro {record_number}: esperadas exatamente 4 colunas.")
    try:
        start, end, repetitions = (int(value) for value in row[:3])
    except ValueError as error:
        raise ValueError(
            f"Registro {record_number}: frames e repetições devem ser inteiros."
        ) from error
    if start < 0 or end < start or repetitions < 0:
        raise ValueError(f"Registro {record_number}: intervalo ou contagem inválidos.")
    activity = row[3].strip()
    if not activity:
        raise ValueError(f"Registro {record_number}: atividade vazia.")
    return {
        "csv_record": record_number,
        "start_frame": start,
        "end_frame": end,
        "repetitions": repetitions,
        "activity": activity,
    }


def inspect_csv(
    path: Path,
    *,
    mmfit_labels: bool = False,
    exercises: Sequence[str] | None = None,
    preview_rows: int = 5,
    delimiter: str = ",",
    encoding: str = "utf-8-sig",
    max_bytes: int = MAX_CSV_BYTES,
) -> dict:
    """Lê CSV em fluxo; não deduz nomes de colunas nem remove cabeçalho.

    Somente --mmfit-labels atribui significado às quatro colunas verificadas.
    Resumos percorrem todo o CSV; prévias são limitadas pelo usuário.
    """
    info = file_metadata(path)
    if preview_rows < 0 or max_bytes <= 0:
        raise ValueError("Prévia deve ser não negativa e limite de bytes, positivo.")
    if len(delimiter) != 1 or delimiter in "\r\n\0":
        raise ValueError("O delimitador deve ser um caractere válido.")
    if info["size_bytes"] > max_bytes:
        raise ValueError(f"CSV excede o limite de {max_bytes} bytes: {path}")
    if exercises is not None and not mmfit_labels:
        raise ValueError("Filtro de exercícios exige --mmfit-labels.")
    targets = set(TARGET_EXERCISES if exercises is None else exercises)
    columns = Counter()
    activities = Counter()
    repetitions = Counter()
    preview = []
    matches = []
    row_count = blank_count = match_count = 0
    with path.open("r", encoding=encoding, newline="") as stream:
        for record_number, row in enumerate(
            csv.reader(stream, delimiter=delimiter, strict=True), start=1
        ):
            if not row:
                blank_count += 1
                continue
            row_count += 1
            columns[len(row)] += 1
            if len(preview) < preview_rows:
                preview.append([cell[:160] for cell in row])
            if mmfit_labels:
                label = parse_mmfit_label(row, record_number)
                activities[label["activity"]] += 1
                repetitions[label["activity"]] += label["repetitions"]
                if label["activity"] in targets:
                    match_count += 1
                    if len(matches) < preview_rows:
                        matches.append(label)
    result = {
        **info,
        "inspection": "mmfit_labels" if mmfit_labels else "csv",
        "header_assumed": False,
        "row_count": row_count,
        "blank_records_skipped": blank_count,
        "column_counts": dict(sorted(columns.items())),
        "preview": preview,
        "preview_limit": preview_rows,
    }
    if mmfit_labels:
        result.update(
            sets_by_activity=dict(sorted(activities.items())),
            repetitions_by_activity=dict(sorted(repetitions.items())),
            target_exercises=sorted(targets),
            target_set_count=match_count,
            target_preview=matches,
            note="Repetições são totais por série, não eventos individuais.",
        )
    return result


def inspect_npy(path: Path) -> dict:
    """Consulta dimensões e dtype via mmap somente de leitura, sem pickle."""
    info = file_metadata(path)
    with path.open("rb") as stream:
        if stream.read(6) != b"\x93NUMPY":
            raise ValueError(f"O arquivo não possui assinatura NPY: {path}")
    array = np.load(path, mmap_mode="r", allow_pickle=False)
    try:
        return {
            **info,
            "inspection": "npy",
            "shape": list(array.shape),
            "ndim": array.ndim,
            "dtype": str(array.dtype),
            "element_count": int(array.size),
            "payload_bytes": int(array.nbytes),
            "note": "Dimensões observadas; significado dos eixos não inferido.",
        }
    finally:
        del array


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", type=Path, default=Path("data/raw"))
    parser.add_argument(
        "--mmfit-labels", action="store_true",
        help="Interpretar um CSV sem cabeçalho como anotações MM-Fit verificadas.",
    )
    parser.add_argument(
        "--exercise", action="append", choices=TARGET_EXERCISES,
        help="Filtrar prévia de séries (repetível; padrão: as três classes do MVP).",
    )
    parser.add_argument("--preview", type=int, default=5, help="Máximo de registros na prévia.")
    parser.add_argument("--delimiter", default=",", help="Separador do CSV; padrão: vírgula.")
    parser.add_argument("--encoding", default="utf-8-sig", help="Codificação do CSV.")
    args = parser.parse_args(argv)
    try:
        if args.preview < 0:
            raise ValueError("--preview deve ser não negativo.")
        if args.path.is_symlink():
            raise ValueError("Links simbólicos não são inspecionados.")
        if args.exercise is not None and not args.mmfit_labels:
            raise ValueError("--exercise exige --mmfit-labels.")
        if args.mmfit_labels and (not args.path.is_file() or args.path.suffix.lower() != ".csv"):
            raise ValueError("--mmfit-labels exige o caminho de um arquivo CSV.")
        if args.path.is_dir():
            report = inventory_directory(args.path)
        elif args.path.suffix.lower() == ".csv":
            report = inspect_csv(
                args.path, mmfit_labels=args.mmfit_labels, exercises=args.exercise,
                preview_rows=args.preview, delimiter=args.delimiter, encoding=args.encoding,
            )
        elif args.path.suffix.lower() == ".npy":
            report = inspect_npy(args.path)
        else:
            report = {**file_metadata(args.path), "inspection": "file_metadata"}
    except (OSError, ValueError, UnicodeError, LookupError, csv.Error, EOFError) as error:
        print(json.dumps({"error": str(error), "path": str(args.path)}), file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Executa o estudo sintético EM-13 e grava um relatório JSON.

Uso (na pasta tools/fps_study):
    python -m fps_study.study --out ../../data/processed/em13_fps_study
    python -m fps_study.study --out ../../data/processed/em13_fps_study --clip CAMINHO.mp4 [--clip ...]

Sem --clip, usa o vídeo-mestre sintético codificado. Com --clip, roda as mesmas
medidas num recorte real (sem alterá-lo), detectando duplicatas por hash de quadro.

Os vídeos gerados ficam fora do Git (data/processed/ é ignorado). O estudo mede
comportamento temporal das duas estratégias de adaptação; não mede acurácia do modelo.
"""

from __future__ import annotations

import argparse
import json
import platform
import time
from pathlib import Path

from . import media
from .timing import TARGET_FPS, diagnose_cadence, passes_engine_pts_check, sample_to_grid

MASTER_SECONDS = 8.0

# Variantes ARTIFICIAIS derivadas do mestre; nenhuma é gravação nativa.
VARIANTS: dict[str, tuple[str, object]] = {
    "cfr_24": ("cfr", 24),
    "cfr_25": ("cfr", 25),
    "cfr_30": ("cfr", 30),
    "cfr_60": ("cfr", 60),
    # Intervalos alternados de 25 e 41,7 ms (média 30 FPS, mas não constante).
    "vfr_alternating": ("vfr", "eq(mod(n,8),0)+eq(mod(n,8),3)"),
    # Intervalos de 33,3 / 25 / 41,7 ms em ciclo.
    "vfr_jitter": ("vfr", "eq(mod(n,12),0)+eq(mod(n,12),4)+eq(mod(n,12),7)"),
    # 30 FPS com 0,4 s faltando (travamento de gravação).
    "cfr_30_gap": ("gap", "not(between(t,3,3.4))"),
}


def _true_times(codes: list[int]) -> list[float]:
    return [c / media.MASTER_FPS for c in codes]


def _error_stats(represented: list[float], true: list[float]) -> dict:
    errors = [abs(r - t) * 1000 for r, t in zip(represented, true)]
    return {
        "max_abs_error_vs_capture_ms": round(max(errors), 3) if errors else None,
        "mean_abs_error_vs_capture_ms": round(sum(errors) / len(errors), 3) if errors else None,
    }


def _strategy_a(variant: Path, out: Path) -> dict:
    start = time.perf_counter()
    media.adapt_cfr_ffmpeg(variant, out, TARGET_FPS)
    elapsed = time.perf_counter() - start
    pts = media.frame_pts(out)
    codes = media.read_codes(out)
    variant_codes = media.read_codes(variant)
    variant_pts = media.frame_pts(variant)
    # Instante que cada quadro de saída afirma representar vs. o pts real do quadro de origem.
    origin_pts = dict(zip(variant_codes, (p - variant_pts[0] for p in variant_pts)))
    duplicates = sum(1 for a, b in zip(codes, codes[1:]) if a == b)
    unused = len(set(variant_codes) - set(codes))
    t0 = pts[0] if pts else 0.0
    return {
        "frames_out": len(pts),
        "span_seconds": round(pts[-1] - t0, 6) if pts else None,
        "duplicates": duplicates,
        "genuine": len(codes) - duplicates,
        "source_frames_unused": unused,
        "passes_engine_pts_check": passes_engine_pts_check(pts),
        "cadence": diagnose_cadence(pts).kind,
        **_error_stats([p - t0 for p in pts], _true_times(codes)),
        "max_abs_error_vs_source_pts_ms": round(max(
            abs((p - t0) - origin_pts[c]) * 1000 for p, c in zip(pts, codes)), 3) if pts else None,
        "wall_seconds": round(elapsed, 4),
    }


def _strategy_b(variant: Path) -> dict:
    start = time.perf_counter()
    pts = media.frame_pts(variant)
    grid = sample_to_grid(pts, TARGET_FPS)
    elapsed = time.perf_counter() - start
    summary = grid.summary(len(pts))
    if grid.rejected:
        return {**summary, "wall_seconds": round(elapsed, 4)}
    codes = media.read_codes(variant)
    chosen = [(s.time - pts[0], codes[s.source_index]) for s in grid.slots if s.source_index is not None]
    return {
        **summary,
        "span_seconds": round(grid.slots[-1].time - grid.slots[0].time, 6) if grid.slots else None,
        **_error_stats([t for t, _ in chosen], _true_times([c for _, c in chosen])),
        "max_abs_error_vs_source_pts_ms": summary["max_abs_error_ms"],
        "wall_seconds": round(elapsed, 4),
    }


def run(out_dir: Path) -> dict:
    media.require_ffmpeg()
    out_dir.mkdir(parents=True, exist_ok=True)
    master = media.make_coded_master(out_dir / "master_120.mp4", MASTER_SECONDS)
    report: dict = {
        "study": "EM-13 sintético",
        "notice": ("Teste técnico de cadência com vídeo sintético codificado. Não usa pessoas, pose, "
                   "features, Random Forest ou contador; não é validação do modelo."),
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
                        "ffmpeg": media._run(["ffmpeg", "-version"]).stdout.decode().splitlines()[0]},
        "master": {"fps": media.MASTER_FPS, "seconds": MASTER_SECONDS, **media.probe_stream(master)},
        "variants": {},
    }
    for name, (kind, arg) in VARIANTS.items():
        path = out_dir / f"{name}.mp4"
        if kind == "cfr":
            media.make_cfr_variant(master, path, float(arg))  # type: ignore[arg-type]
        elif kind == "vfr":
            media.make_vfr_variant(master, path, str(arg))
        else:
            base = out_dir / "cfr_30.mp4"
            if not base.exists():
                media.make_cfr_variant(master, base, 30.0)
            media.make_vfr_variant(base, path, str(arg))
        pts = media.frame_pts(path)
        report["variants"][name] = {
            "artificial": True,
            "declared": media.probe_stream(path),
            "cadence": diagnose_cadence(pts).to_dict(),
            "accepted_by_engine_today": passes_engine_pts_check(pts),
            "strategy_a_ffmpeg_cfr": _strategy_a(path, out_dir / f"{name}__a_cfr30.mp4"),
            "strategy_b_timestamp_grid": _strategy_b(path),
        }
    return report


CLIP_VARIANTS: dict[str, tuple[str, object]] = {
    "cfr_24": ("cfr", 24),
    "cfr_25": ("cfr", 25),
    "cfr_60": ("cfr", 60),
    "vfr_jitter": ("vfr", "not(eq(mod(n,7),3))"),
}


def _strategy_a_hashes(variant: Path, out: Path) -> dict:
    start = time.perf_counter()
    media.adapt_cfr_ffmpeg(variant, out, TARGET_FPS)
    elapsed = time.perf_counter() - start
    pts = media.frame_pts(out)
    hashes = media.frame_hashes(out)
    source = media.frame_hashes(variant)
    duplicates = sum(1 for a, b in zip(hashes, hashes[1:]) if a == b)
    return {
        "frames_out": len(pts),
        "duplicates": duplicates,
        "genuine": len(hashes) - duplicates,
        "source_frames_unused": len(set(source) - set(hashes)),
        "passes_engine_pts_check": passes_engine_pts_check(pts),
        "cadence": diagnose_cadence(pts).kind,
        "wall_seconds": round(elapsed, 4),
    }


def run_clip(clip: Path, out_dir: Path) -> dict:
    """Mesmo estudo sobre um recorte real. O original só é lido; o hash prova que não mudou."""
    media.require_ffmpeg()
    out_dir.mkdir(parents=True, exist_ok=True)
    before = media.file_sha256(clip)
    pts = media.frame_pts(clip)
    entry: dict = {
        "file": clip.name,
        "sha256": before,
        "declared": media.probe_stream(clip),
        "cadence": diagnose_cadence(pts).to_dict(),
        "accepted_by_engine_today": passes_engine_pts_check(pts),
        "original": {"strategy_b_timestamp_grid": _strategy_b_plain(clip)},
        "variants": {},
    }
    for name, (kind, arg) in CLIP_VARIANTS.items():
        path = out_dir / f"{clip.stem}__{name}.mp4"
        if kind == "cfr":
            media.make_cfr_variant(clip, path, float(arg))  # type: ignore[arg-type]
        else:
            media.make_vfr_variant(clip, path, str(arg))
        vpts = media.frame_pts(path)
        entry["variants"][name] = {
            "artificial": True,
            "cadence": diagnose_cadence(vpts).kind,
            "accepted_by_engine_today": passes_engine_pts_check(vpts),
            "strategy_a_ffmpeg_cfr": _strategy_a_hashes(path, out_dir / f"{clip.stem}__{name}__a.mp4"),
            "strategy_b_timestamp_grid": _strategy_b_plain(path),
        }
    entry["original_unchanged"] = media.file_sha256(clip) == before
    return entry


def _strategy_b_plain(path: Path) -> dict:
    start = time.perf_counter()
    pts = media.frame_pts(path)
    grid = sample_to_grid(pts, TARGET_FPS)
    return {**grid.summary(len(pts)), "wall_seconds": round(time.perf_counter() - start, 4)}


def to_markdown(report: dict) -> str:
    rows = ["| Variante | Cadência | Aceita hoje | A: quadros | A: duplicados | A: descartados | A: erro vs pts (ms) "
            "| A: passa 0,5 ms | A: tempo (s) | B: vagas | B: genuínas | B: lacunas | B: lacunas por empate "
            "| B: erro vs pts (ms) | B: tempo (s) |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for name, v in report["variants"].items():
        a, b = v["strategy_a_ffmpeg_cfr"], v["strategy_b_timestamp_grid"]
        rows.append(
            f"| {name} | {v['cadence']['kind']} | {'sim' if v['accepted_by_engine_today'] else 'não'} "
            f"| {a['frames_out']} | {a['duplicates']} | {a['source_frames_unused']} | {a['max_abs_error_vs_source_pts_ms']} "
            f"| {'sim' if a['passes_engine_pts_check'] else 'não'} | {a['wall_seconds']} "
            f"| {b['slots']} | {b['genuine']} | {b['gaps']} | {b['gaps_from_blocked_reuse']} "
            f"| {b.get('max_abs_error_vs_source_pts_ms')} | {b['wall_seconds']} |")
    return "\n".join(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="Pasta de saída fora do Git.")
    parser.add_argument("--clip", type=Path, action="append", default=[],
                        help="Recorte real (somente leitura). Pode repetir.")
    args = parser.parse_args()
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    if args.clip:
        clips = {clip.name: run_clip(clip, args.out / clip.stem) for clip in args.clip}
        report_path = args.out / "clips_report.json"
        report_path.write_text(json.dumps(clips, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Relatório: {report_path}")
        return
    report = run(args.out)
    (args.out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(to_markdown(report))


if __name__ == "__main__":
    main()

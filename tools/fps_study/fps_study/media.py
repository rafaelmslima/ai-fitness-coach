"""Operações de vídeo com FFmpeg/ffprobe para o estudo EM-13.

Nada aqui altera arquivos de entrada: toda saída vai para um caminho novo.
Os vídeos sintéticos usam codificação sem perdas (x264 -qp 0) para que o
índice gravado em cada quadro possa ser lido de volta com exatidão.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import numpy as np

TIMESCALE = "90000"  # divide exatamente 1/24, 1/25, 1/30, 1/60 e 1/120 s
CODE_W, CODE_H, BLOCKS = 96, 32, 3
MASTER_FPS = 120


class MediaError(RuntimeError):
    pass


def require_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise MediaError(f"{tool} não encontrado no PATH.")


def _run(args: list[str]) -> subprocess.CompletedProcess:
    proc = subprocess.run(args, capture_output=True)
    if proc.returncode != 0:
        raise MediaError(f"{args[0]} falhou ({proc.returncode}): {proc.stderr.decode(errors='replace')[-600:]}")
    return proc


def probe_stream(path: Path) -> dict:
    """Metadados declarados do primeiro fluxo de vídeo."""
    out = _run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                "stream=codec_name,width,height,r_frame_rate,avg_frame_rate,nb_frames,duration,time_base",
                "-of", "default=nw=1", str(path)]).stdout.decode()
    info = dict(line.split("=", 1) for line in out.strip().splitlines() if "=" in line)

    def rate(text: str) -> float | None:
        try:
            num, den = text.split("/")
            return float(num) / float(den) if float(den) else None
        except (ValueError, AttributeError):
            return None

    return {
        "codec": info.get("codec_name"),
        "width": int(info["width"]) if info.get("width") else None,
        "height": int(info["height"]) if info.get("height") else None,
        "r_frame_rate": rate(info.get("r_frame_rate", "")),
        "avg_frame_rate": rate(info.get("avg_frame_rate", "")),
        "nb_frames": int(info["nb_frames"]) if info.get("nb_frames", "N/A").isdigit() else None,
        "duration": float(info["duration"]) if info.get("duration", "N/A") not in ("N/A", "") else None,
        "time_base": info.get("time_base"),
    }


def frame_pts(path: Path) -> list[float]:
    """Timestamps reais de apresentação de cada quadro decodificado, em segundos."""
    out = _run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                "frame=best_effort_timestamp_time", "-of", "csv=p=0", str(path)]).stdout.decode()
    return [float(v) for v in out.split() if v.strip() and v.strip() != "N/A"]


def _encode_args(out: Path) -> list[str]:
    return ["-c:v", "libx264", "-qp", "0", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-video_track_timescale", TIMESCALE, "-an", "-y", str(out)]


def make_coded_master(out: Path, seconds: float = 8.0, fps: int = MASTER_FPS) -> Path:
    """Vídeo-mestre CFR em que cada quadro grava o próprio índice em 3 blocos de cinza."""
    digit = lambda shift: f"mod(floor(N/{16 ** shift}),16)*16+8"  # noqa: E731
    lum = f"if(lt(X,32),{digit(0)},if(lt(X,64),{digit(1)},{digit(2)}))"
    _run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
          f"nullsrc=s={CODE_W}x{CODE_H}:r={fps}:d={seconds},geq=lum='{lum}':cb=128:cr=128",
          *_encode_args(out)])
    return out


def make_cfr_variant(src: Path, out: Path, fps: float) -> Path:
    """Reamostra para FPS constante com a mesma duração (filtro fps, arredondamento ao mais próximo).

    Variante ARTIFICIAL: não equivale a uma gravação nativa nessa taxa.
    """
    _run(["ffmpeg", "-v", "error", "-i", str(src), "-vf", f"fps={fps}", "-fps_mode", "cfr",
          *_encode_args(out)])
    return out


def make_vfr_variant(src: Path, out: Path, select_expr: str) -> Path:
    """Mantém um subconjunto de quadros com os timestamps originais (VFR controlado)."""
    _run(["ffmpeg", "-v", "error", "-i", str(src), "-vf", f"select='{select_expr}'",
          "-fps_mode", "passthrough", *_encode_args(out)])
    return out


def adapt_cfr_ffmpeg(src: Path, out: Path, fps: float = 30.0) -> Path:
    """Estratégia A: gera vídeo intermediário CFR a 30 FPS (duplica/descarta quadros)."""
    _run(["ffmpeg", "-v", "error", "-i", str(src), "-vf", f"fps={fps}", "-fps_mode", "cfr",
          *_encode_args(out)])
    return out


def read_codes(path: Path) -> list[int]:
    """Lê o índice do mestre gravado em cada quadro de um vídeo derivado do mestre."""
    # yuv420p cru: o plano Y sai exatamente como foi gravado. Pedir "gray" reescalaria
    # a faixa limitada (16–235) para a cheia e corromperia os códigos.
    raw = _run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "yuv420p",
                "-fps_mode", "passthrough", "-"]).stdout
    luma = CODE_W * CODE_H
    frame = luma * 3 // 2
    if len(raw) % frame:
        raise MediaError("Tamanho de quadro inesperado; o vídeo não é derivado do mestre codificado.")
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, frame)[:, :luma].reshape(-1, CODE_H, CODE_W)
    block = CODE_W // BLOCKS
    # Média do miolo de cada bloco, longe das bordas onde o croma vaza.
    digits = [np.rint((frames[:, 8:-8, b * block + 6:(b + 1) * block - 6].mean(axis=(1, 2)) - 8) / 16)
              for b in range(BLOCKS)]
    codes = digits[0] + 16 * digits[1] + 256 * digits[2]
    return [int(c) for c in codes]


def frame_hashes(path: Path) -> list[str]:
    """MD5 de cada quadro decodificado (yuv420p). Quadros idênticos têm o mesmo hash."""
    out = _run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-pix_fmt", "yuv420p",
                "-fps_mode", "passthrough", "-f", "framemd5", "-"]).stdout.decode()
    return [line.rsplit(",", 1)[1].strip() for line in out.splitlines()
            if line and not line.startswith("#")]


def file_sha256(path: Path) -> str:
    import hashlib
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()

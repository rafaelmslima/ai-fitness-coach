"""Adaptador de MP4 para 30 FPS CFR sem inventar quadros (EM-14).

Uso previsto pela API, ANTES de `analyze_video`, dentro do diretório temporário
que a própria API já cria e limpa:

    result = adapt_to_30fps(Path(upload), Path(tmpdir))
    if result.status == "rejected":   # mantém a recusa de hoje (422 com result.code)
    else: analyze_video(str(result.output_path)); anexar result.warning se houver

- Nunca altera o arquivo de origem (o SHA-256 é conferido antes e depois).
- Quadros selecionados são regravados SEM PERDAS (x264 -qp 0): os pixels que o
  modelo vê são idênticos aos decodificados do original; só os tempos mudam.
- Não interpola nem reordena; só repete um quadro em falha isolada, contada no
  relatório e no aviso (ver plan.py).
- Requer `ffmpeg` e `ffprobe` no PATH; sem eles devolve ADAPTER_UNAVAILABLE e o
  chamador deve manter o comportamento atual.

Não está ligado à API: integração e liberação dependem da validação da RA-17.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .plan import TARGET_FPS, AdapterPolicy, FramePlan, passes_engine_rule, plan_frames

OUTPUT_NAME = "adapted_30fps.mp4"
# Formatos que o x264 sem perdas preserva sem conversão de cor.
LOSSLESS_PIX_FMTS = {"yuv420p", "yuvj420p"}


@dataclass
class AdaptationResult:
    status: str
    """passthrough, adapted ou rejected."""
    code: str | None
    """Código no padrão do contrato REST quando rejected (ex.: UNSUPPORTED_FPS)."""
    message: str
    output_path: Path | None
    """Original quando passthrough; novo arquivo em workdir quando adapted."""
    warning: str | None = None
    """Aviso legível para anexar a AnalysisResult.warnings quando adapted."""
    report: dict = field(default_factory=dict)
    """Proveniência e qualidade, para log/auditoria."""


class _Failure(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _run(args: list[str], code: str = "INVALID_VIDEO") -> str:
    proc = subprocess.run(args, capture_output=True)
    if proc.returncode != 0:
        raise _Failure(code, f"{args[0]} falhou: {proc.stderr.decode(errors='replace')[-300:].strip()}")
    return proc.stdout.decode(errors="replace")


def _rate(text: str | None) -> float | None:
    try:
        num, den = (text or "").split("/")
        return float(num) / float(den) if float(den) else None
    except ValueError:
        return None


def probe(path: Path) -> dict:
    """Metadados do primeiro fluxo de vídeo e timestamps reais de cada quadro."""
    out = _run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                "stream=codec_name,width,height,pix_fmt,avg_frame_rate,r_frame_rate:stream_side_data=rotation",
                "-of", "default=nw=1", str(path)])
    info: dict = {}
    for line in out.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            info.setdefault(key.strip(), value.strip())
    if "width" not in info:
        raise _Failure("INVALID_VIDEO", "O arquivo não tem fluxo de vídeo legível.")
    pts_out = _run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                    "frame=best_effort_timestamp_time", "-of", "csv=p=0", str(path)])
    pts: list[float] = []
    for value in pts_out.split():
        if value in ("", "N/A"):
            raise _Failure("UNRELIABLE_TIMESTAMPS", "Há quadros sem timestamp.")
        pts.append(float(value))
    rotation = int(float(info.get("rotation", 0) or 0))
    width, height = int(info["width"]), int(info["height"])
    if rotation % 180:
        width, height = height, width  # o decodificador entrega os quadros já rotacionados
    return {
        "codec": info.get("codec_name"), "width": width, "height": height,
        "pix_fmt": info.get("pix_fmt"), "rotation": rotation,
        "avg_frame_rate": _rate(info.get("avg_frame_rate")),
        "r_frame_rate": _rate(info.get("r_frame_rate")),
        "pts": pts,
    }


def _frame_bytes(width: int, height: int) -> int:
    return width * height + 2 * ((width + 1) // 2) * ((height + 1) // 2)


def _write_selected(source: Path, output: Path, info: dict, selected: list[int], pix_fmt: str) -> int:
    """Decodifica tudo, regrava só os quadros escolhidos, um por vaga, a 30 FPS exatos."""
    size = _frame_bytes(info["width"], info["height"])
    wanted = Counter(selected)  # quadro repetido em falha isolada é escrito duas vezes
    decoder = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-i", str(source), "-map", "0:v:0", "-fps_mode", "passthrough",
         "-f", "rawvideo", "-pix_fmt", pix_fmt, "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    encoder = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", pix_fmt,
         "-s", f"{info['width']}x{info['height']}", "-framerate", f"{TARGET_FPS:g}", "-i", "-",
         "-c:v", "libx264", "-qp", "0", "-preset", "veryfast", "-pix_fmt", pix_fmt,
         "-video_track_timescale", "90000", "-movflags", "+faststart", "-an", "-y", str(output)],
        stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    decoded = 0
    try:
        assert decoder.stdout and encoder.stdin
        while True:
            frame = decoder.stdout.read(size)
            if not frame:
                break
            if len(frame) != size:
                raise _Failure("INVALID_VIDEO", "Quadro decodificado incompleto.")
            for _ in range(wanted.get(decoded, 0)):
                encoder.stdin.write(frame)
            decoded += 1
    finally:
        if encoder.stdin:
            encoder.stdin.close()
        decoder.wait()
        encoder.wait()
    if decoder.returncode != 0:
        raise _Failure("INVALID_VIDEO", "Falha ao decodificar o vídeo de origem.")
    if encoder.returncode != 0:
        raise _Failure("ADAPTER_FAILED", "Falha ao gravar o vídeo adaptado.")
    return decoded


def _br(value: float, digits: int) -> str:
    return f"{value:.{digits}g}".replace(".", ",")


def _warning(plan: FramePlan, info: dict) -> str:
    fps = plan.nominal_fps or 0.0
    repeated = plan.repeated_slots
    trimmed = plan.trimmed_start_frames + plan.trimmed_end_frames
    if abs(plan.time_scale - 1) >= 0.0005:
        fps = plan.measured_fps or fps
        clock = (f"; tempo do vídeo ajustado em {_br(abs(plan.time_scale - 1) * 100, 2)}% "
                 f"para a taxa de 30 FPS")
    else:
        clock = ""
    if repeated or trimmed:
        details = []
        if trimmed:
            details.append(f"{trimmed} quadro{'s' if trimmed > 1 else ''} da borda "
                           f"cortado{'s' if trimmed > 1 else ''} por falha da gravação")
        if repeated:
            plural = "s" if repeated > 1 else ""
            details.append(f"{repeated} quadro{plural} repetido{plural} no meio do vídeo; "
                           "a contagem de repetições pode ficar indisponível")
        return (f"[FPS_ADAPTED] Vídeo de {_br(fps, 4)} FPS ajustado para 30 FPS constantes: "
                f"quadros reposicionados em até {_br(plan.max_shift_ms or 0.0, 2)} ms{clock}; "
                + "; ".join(details) + ".")
    if plan.unused_source_frames:
        return (f"[FPS_ADAPTED] Vídeo de {_br(fps, 3)} FPS reduzido para 30 FPS: "
                f"{len(plan.selected)} de {plan.source_frames} quadros usados, sem duplicar nenhum{clock}.")
    return (f"[FPS_ADAPTED] Vídeo de {_br(fps, 4)} FPS ajustado para 30 FPS constantes: "
            f"quadros reposicionados em até {_br(plan.max_shift_ms or 0.0, 2)} ms, sem duplicar nem descartar{clock}.")


def adapt_to_30fps(source: Path, workdir: Path, policy: AdapterPolicy = AdapterPolicy()) -> AdaptationResult:
    """Prepara `source` para o motor de 30 FPS CFR. Ver docstring do módulo."""
    started = time.perf_counter()
    report: dict = {"adapter": "EM-14 v1", "policy": policy.__dict__.copy()}

    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        return AdaptationResult("rejected", "ADAPTER_UNAVAILABLE",
                                "FFmpeg/ffprobe não encontrados; mantenha o fluxo atual.", None, report=report)

    output = workdir / OUTPUT_NAME
    source_sha = _sha256(source)
    report["source"] = {"sha256": source_sha, "bytes": source.stat().st_size}
    try:
        info = probe(source)
        pts = info.pop("pts")
        report["source"].update({**info, "frames": len(pts)})
        plan = plan_frames(pts, info["avg_frame_rate"], policy)
        report["plan"] = plan.summary()

        if plan.decision == "REJECT":
            return AdaptationResult("rejected", plan.code, plan.reason, None, report=report)
        if plan.decision == "PASSTHROUGH":
            return AdaptationResult("passthrough", None, plan.reason, source, report=report)

        pix_fmt = info["pix_fmt"] if info["pix_fmt"] in LOSSLESS_PIX_FMTS else "yuv420p"
        report["pixel_format"] = {"source": info["pix_fmt"], "output": pix_fmt,
                                  "converted": pix_fmt != info["pix_fmt"]}
        workdir.mkdir(parents=True, exist_ok=True)
        decoded = _write_selected(source, output, info, plan.selected, pix_fmt)
        if decoded != len(pts):
            raise _Failure("INVALID_VIDEO", f"Decodificados {decoded} quadros; ffprobe listou {len(pts)}.")

        check = probe(output)
        out_pts = check.pop("pts")
        if len(out_pts) != len(plan.selected) or not passes_engine_rule(out_pts, check["avg_frame_rate"]):
            raise _Failure("ADAPTER_FAILED", "O vídeo adaptado não cumpre 30 FPS CFR; descartado.")
        report["output"] = {"sha256": _sha256(output), "frames": len(out_pts),
                            "duration_seconds": round(out_pts[-1] - out_pts[0] + 1 / TARGET_FPS, 6)}
    except _Failure as failure:
        output.unlink(missing_ok=True)
        return AdaptationResult("rejected", failure.code, str(failure), None, report=report)
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    finally:
        report["seconds"] = round(time.perf_counter() - started, 4)
        if _sha256(source) != source_sha:  # salvaguarda: nunca deveria acontecer
            raise RuntimeError("O arquivo de origem mudou durante a adaptação.")

    return AdaptationResult("adapted", None, plan.reason, output, warning=_warning(plan, info), report=report)

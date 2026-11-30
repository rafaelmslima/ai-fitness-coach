"""Reproduz um vídeo como se fosse a câmera ao vivo e imprime os estados e o resultado final.

Envia quadros JPEG (lado maior 960, qualidade 0,6) com instantes de captura a ~`--fps`, com tremor
de entrega (`--jitter-ms`), perdas (`--drop`) e, opcionalmente, uma pausa no meio do vídeo
(`--pause-seconds`, repete o quadro congelado). Sem `--url` usa `LiveSession` em processo (relógio
da sessão = instante do quadro); com `--url ws://...` envia pelo WebSocket em tempo real.

Uso: python -m scripts.live_replay VIDEO [--fps 20] [--jitter-ms 15] [--drop 0.03] [--url URL]
                                          [--pause-seconds 0] [--pause-at 0.5] [--seed 1]
Saída: JSON com `states` (todos os recebidos), `closed` e `summary` (latência, FPS, oscilações).
"""

from __future__ import annotations

import argparse
import bisect
import json
import random
import statistics
import struct
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

MAX_SIDE = 960
JPEG_QUALITY = 60  # 0,6 no navegador
CAPTURE_OFFSET_MS = 123456.0  # instantes monotônicos arbitrários, como performance.now()


def read_video(path: str) -> tuple[list[float], list[np.ndarray]]:
    """PTS (ms) e quadros BGR reduzidos para lado maior MAX_SIDE, sem espelhar."""
    capture = cv2.VideoCapture(path)
    if not capture.isOpened():
        raise SystemExit(f"Não foi possível abrir {path}")
    pts, frames = [], []
    while capture.grab():
        pts.append(float(capture.get(cv2.CAP_PROP_POS_MSEC)))
        _, bgr = capture.retrieve()
        height, width = bgr.shape[:2]
        scale = MAX_SIDE / max(height, width)
        if scale < 1:
            bgr = cv2.resize(bgr, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
        frames.append(bgr)
    capture.release()
    if len(pts) < 2:
        raise SystemExit("Vídeo sem quadros suficientes.")
    return pts, frames


def build_timeline(pts: list[float], fps: float, jitter_ms: float, drop: float, pause_seconds: float,
                   pause_at: float, rng: random.Random, repeat: int = 1) -> list[tuple[float, int]]:
    """Lista (instante de captura em ms, índice do quadro de origem)."""
    origin = pts[0]
    duration = pts[-1] - origin
    pause_ms = pause_seconds * 1000
    # repeat > 1: vídeo, pausa (quadro final congelado), vídeo...; senão a pausa entra em `pause_at`
    pause_t = duration if repeat > 1 else pause_at * duration
    total = repeat * duration + (repeat - 1) * pause_ms if repeat > 1 else duration + pause_ms
    step = 1000 / fps

    def source_index(virtual: float) -> int:
        if repeat > 1:
            cycle = duration + pause_ms
            n, offset = divmod(virtual, cycle)
            src = min(offset, duration) if n < repeat else duration
        elif virtual < pause_t or pause_ms == 0:
            src = virtual
        elif virtual < pause_t + pause_ms:
            src = pause_t  # quadro congelado
        else:
            src = virtual - pause_ms
        src += origin
        j = bisect.bisect_left(pts, src)
        if j == 0:
            return 0
        if j >= len(pts):
            return len(pts) - 1
        return j if pts[j] - src < src - pts[j - 1] else j - 1

    timeline, k, previous = [], 0, -1.0
    while k * step <= total:
        nominal = k * step
        t = nominal + (rng.uniform(-jitter_ms, jitter_ms) if k and jitter_ms else 0.0)
        t = max(t, previous + 1.0)
        k += 1
        if rng.random() < drop:
            continue
        previous = t
        timeline.append((CAPTURE_OFFSET_MS + t, source_index(min(t, total))))
    return timeline


def encode(frames: list[np.ndarray], cache: dict, index: int) -> bytes:
    if index not in cache:
        _, buffer = cv2.imencode(".jpg", frames[index], [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
        cache[index] = buffer.tobytes()
    return cache[index]


def summarize(states: list[dict], latency_pose: list[float], latency_state: list[float], frames_sent: int,
              wall_seconds: float, dropped_by_script: int) -> dict:
    """Oscilações: quedas da contagem dentro de uma série (7 -> 6) e trocas de exercício."""
    drops, switches, last = 0, 0, {}
    for state in states:
        if state["state"] != "active" or state["current_set"] is None:
            continue
        index = state["current_set"]["index"]
        previous = last.get(index)
        if previous and state["repetitions"] is not None and previous["repetitions"] is not None \
                and state["repetitions"] < previous["repetitions"]:
            drops += 1
        if previous and state["exercise"] != previous["exercise"] and previous["exercise"] is not None:
            switches += 1
        last[index] = {"repetitions": state["repetitions"], "exercise": state["exercise"]}
    fps = [s["measured_fps"] for s in states if s.get("measured_fps")]

    def pct(values, q):
        return round(sorted(values)[min(len(values) - 1, int(q * len(values)))], 1) if values else None

    return {"frames_sent": frames_sent, "frames_dropped_by_script": dropped_by_script,
            "wall_seconds": round(wall_seconds, 1), "count_decreases": drops, "exercise_switches": switches,
            "measured_fps_median": round(statistics.median(fps), 1) if fps else None,
            "latency_ms": {"pose_median": pct(latency_pose, .5), "pose_p95": pct(latency_pose, .95),
                           "pose_max": round(max(latency_pose), 1) if latency_pose else None,
                           "state_median": pct(latency_state, .5), "state_p95": pct(latency_state, .95)}}


def run_in_process(timeline, frames, rng_unused=None):
    from src.api.live import real_session_factory

    now = {"t": 0.0}
    session, release = real_session_factory(SimpleNamespace(state=SimpleNamespace()))
    session.clock = lambda: now["t"]
    cache, states, lat_pose, lat_state, start = {}, [], [], [], time.perf_counter()
    try:
        for t, index in timeline:
            jpeg = encode(frames, cache, index)
            now["t"] = (t - CAPTURE_OFFSET_MS) / 1000
            began = time.perf_counter()
            messages = session.on_frame(t, jpeg)
            elapsed = (time.perf_counter() - began) * 1000
            for message in messages:
                if message["type"] == "pose":
                    lat_pose.append(elapsed)
                elif message["type"] == "state":
                    states.append(message)
                    lat_state.append(elapsed)
                elif message["type"] == "error":
                    raise SystemExit(f"Erro da sessão: {message}")
        closed = session.stop()
    finally:
        release()
    return states, closed, lat_pose, lat_state, time.perf_counter() - start, session.stats


def run_websocket(url: str, timeline, frames):
    from websockets.sync.client import connect

    cache = {}
    sent_at: dict[float, float] = {}
    states, lat_pose, lat_state = [], [], []
    result = {"closed": None, "error": None}
    for _, index in timeline:  # codifica antes: o custo de JPEG não entra no ritmo de envio
        encode(frames, cache, index)
    with connect(url, max_size=None) as ws:
        ws.send(json.dumps({"type": "start", "protocol": "live/1", "facing": "environment"}))
        ready = json.loads(ws.recv(timeout=60))
        if ready.get("type") != "ready":
            raise SystemExit(f"Servidor recusou: {ready}")

        def receive() -> None:
            try:
                while True:
                    message = json.loads(ws.recv())
                    now = time.perf_counter()
                    if message["type"] == "pose":
                        if message["t"] in sent_at:
                            lat_pose.append((now - sent_at[message["t"]]) * 1000)
                    elif message["type"] == "state":
                        states.append(message)
                        if message["t"] in sent_at:
                            lat_state.append((now - sent_at[message["t"]]) * 1000)
                    elif message["type"] == "closed":
                        result["closed"] = message
                        return
                    elif message["type"] == "error":
                        result["error"] = message
                        return
            except Exception as exc:  # conexão fechada
                result["error"] = {"type": "error", "code": "CLIENT", "message": repr(exc)}

        thread = threading.Thread(target=receive, daemon=True)
        thread.start()
        start = time.perf_counter()
        first_t = timeline[0][0]
        for t, index in timeline:
            delay = start + (t - first_t) / 1000 - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
            sent_at[t] = time.perf_counter()
            ws.send(struct.pack("<d", t) + cache[index])
            if result["error"]:
                break
        ws.send(json.dumps({"type": "stop"}))
        thread.join(timeout=120)
        wall = time.perf_counter() - start
    if result["error"]:
        raise SystemExit(f"Erro da sessão: {result['error']}")
    return states, result["closed"], lat_pose, lat_state, wall, {}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video")
    parser.add_argument("--fps", type=float, default=20.0)
    parser.add_argument("--jitter-ms", type=float, default=15.0)
    parser.add_argument("--drop", type=float, default=0.03)
    parser.add_argument("--url", default=None, help="ws://host:porta/api/v1/live; sem isso, em processo")
    parser.add_argument("--pause-seconds", type=float, default=0.0)
    parser.add_argument("--pause-at", type=float, default=0.5, help="fração do vídeo em que a pausa começa")
    parser.add_argument("--repeat", type=int, default=1, help="toca o vídeo N vezes, com a pausa entre as vezes")
    parser.add_argument("--seed", type=int, default=1)
    args = parser.parse_args(argv)
    rng = random.Random(args.seed)
    pts, frames = read_video(args.video)
    timeline = build_timeline(pts, args.fps, args.jitter_ms, args.drop, args.pause_seconds, args.pause_at, rng, args.repeat)
    total_ms = ((pts[-1] - pts[0]) * args.repeat + args.pause_seconds * 1000 * max(1, args.repeat - 1)) if args.repeat > 1 else (pts[-1] - pts[0] + args.pause_seconds * 1000)
    expected = int(total_ms / (1000 / args.fps)) + 1
    runner = (lambda: run_websocket(args.url, timeline, frames)) if args.url else (lambda: run_in_process(timeline, frames))
    states, closed, lat_pose, lat_state, wall, stats = runner()
    summary = summarize(states, lat_pose, lat_state, len(timeline), wall, expected - len(timeline))
    if stats:
        summary["session_stats"] = {k: round(v, 3) if isinstance(v, float) else v for k, v in stats.items()}
    json.dump({"video": Path(args.video).name, "args": {k: v for k, v in vars(args).items() if k != "video"},
               "states": states, "closed": closed, "summary": summary}, sys.stdout, ensure_ascii=False, indent=1)
    print()


if __name__ == "__main__":
    main()

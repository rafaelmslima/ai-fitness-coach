#!/usr/bin/env python3
"""Captura webcam, extrai features localmente e consulta uma API local de LLM."""

import argparse
import os
from pathlib import Path

import cv2

from src.live_camera_llm.live import LiveFeatureBuffer, extract_window, classify_live_feature_window
from src.live_camera_llm.llm import OpenAIClient, OpenAICompatibleClient


def load_local_env():
    """Load ignored local .env files without a new dependency."""
    root = Path(__file__).resolve().parents[1]
    for path in (root / ".env", root / "src/live_camera_llm/.env"):
        if not path.is_file():
            continue
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            name = name.strip()
            value = value.strip().strip('"').strip("'")
            if name and name not in os.environ:
                os.environ[name] = value


def main():
    load_local_env()
    parser = argparse.ArgumentParser()
    parser.add_argument("--camera", type=int, default=int(os.environ.get("CAMERA_INDEX", "0")))
    parser.add_argument("--provider", choices=("openai", "compatible"), default=os.environ.get("LLM_PROVIDER", "compatible"))
    parser.add_argument("--model", default=os.environ.get("LLM_MODEL", ""))
    parser.add_argument("--base-url", default=os.environ.get("LLM_BASE_URL", "http://127.0.0.1:11434/v1"))
    parser.add_argument("--api-key", default=os.environ.get("OPENAI_API_KEY", os.environ.get("LLM_API_KEY", "")))
    args = parser.parse_args()

    from src.data.processing_run import check_model
    from src.models.video_engine import ROOT

    _, _, pose_model = check_model(ROOT)
    capture = cv2.VideoCapture(args.camera)
    if not capture.isOpened():
        raise SystemExit("Câmera indisponível.")

    buffer = LiveFeatureBuffer()
    if args.provider == "openai":
        if not args.api_key:
            raise SystemExit("OPENAI_API_KEY não configurada.")
        client = OpenAIClient(api_key=args.api_key, model=args.model or "gpt-4.1-mini")
    else:
        client = OpenAICompatibleClient(
            base_url=args.base_url,
            model=args.model or "llama3.2:3b",
            api_key=args.api_key,
        )
    try:
        from src.pose.extraction import mediapipe_detector
        with mediapipe_detector(pose_model) as detector:
            while True:
                ok, frame = capture.read()
                if not ok:
                    print("Falha ao capturar um frame.")
                    break
                cv2.imshow("AI Fitness Coach - ao vivo", frame)
                buffer.add(frame)
                if buffer.is_ready():
                    window = extract_window(buffer, detector)
                    if window:
                        names, values = window
                        try:
                            result = classify_live_feature_window(names, values, client)
                            print(result.exercise, "-", result.reasoning, flush=True)
                        except (RuntimeError, ValueError) as exc:
                            print(f"INCONCLUSIVO: {exc}", flush=True)
                if cv2.waitKey(1) & 0xFF == 27:
                    break
    finally:
        capture.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()

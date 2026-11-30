import { useCallback, useEffect, useRef, useState } from "react";
import type { Facing } from "../services/liveClient.ts";

export type CameraError = "insecure" | "denied" | "no_camera" | "unknown";

export const CAMERA_MESSAGES: Record<CameraError, string> = {
  insecure: "A câmera precisa de conexão segura. Abra pelo link https do modo demonstração.",
  denied: "Não consegui acessar a câmera. Libere o acesso nas configurações do navegador e tente de novo.",
  no_camera: "Não encontrei uma câmera neste aparelho.",
  unknown: "Não foi possível abrir a câmera. Tente de novo.",
};

export interface CameraEnvironment {
  isSecureContext: boolean;
  mediaDevices?: MediaDevices;
}

export interface CameraResult {
  stream: MediaStream | null;
  error: CameraError | null;
}

export function stopStream(stream: MediaStream | null) {
  stream?.getTracks().forEach((track) => track.stop());
}

/** Abre a câmera; nunca chama getUserMedia fora de contexto seguro. */
export async function openCamera(facing: Facing, env: CameraEnvironment): Promise<CameraResult> {
  if (!env.isSecureContext) return { stream: null, error: "insecure" };
  if (!env.mediaDevices?.getUserMedia) return { stream: null, error: "unknown" };
  try {
    const stream = await env.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: facing }, width: { ideal: 1280 }, height: { ideal: 720 }, frameRate: { ideal: 30 } },
      audio: false,
    });
    return { stream, error: null };
  } catch (cause) {
    const name = cause instanceof DOMException || cause instanceof Error ? cause.name : "";
    if (name === "NotAllowedError" || name === "SecurityError" || name === "PermissionDeniedError") {
      return { stream: null, error: "denied" };
    }
    if (name === "NotFoundError" || name === "DevicesNotFoundError" || name === "OverconstrainedError") {
      return { stream: null, error: "no_camera" };
    }
    return { stream: null, error: "unknown" };
  }
}

interface WakeLockSentinelLike { release(): Promise<void> }

/** Mantém a tela acesa enquanto a câmera está ligada (quando o navegador permite). */
function useWakeLock(active: boolean) {
  useEffect(() => {
    if (!active) return;
    let sentinel: WakeLockSentinelLike | null = null;
    let cancelled = false;
    const wakeLock = (navigator as Navigator & {
      wakeLock?: { request(type: "screen"): Promise<WakeLockSentinelLike> };
    }).wakeLock;

    async function acquire() {
      if (!wakeLock || document.visibilityState !== "visible") return;
      try {
        const next = await wakeLock.request("screen");
        if (cancelled) void next.release().catch(() => undefined);
        else sentinel = next;
      } catch {
        // Sem wake lock a tela pode apagar; a captura retoma ao voltar.
      }
    }
    // O navegador solta o bloqueio ao ocultar a aba; pedimos de novo ao voltar.
    const onVisible = () => { if (document.visibilityState === "visible") void acquire(); };
    void acquire();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      cancelled = true;
      document.removeEventListener("visibilitychange", onVisible);
      void sentinel?.release().catch(() => undefined);
      sentinel = null;
    };
  }, [active]);
}

/**
 * Câmera do aparelho. `enabled=false` mantém tudo desligado (a câmera só abre ao tocar em Começar).
 * Ao voltar para a aba com a câmera interrompida pelo sistema, ela é aberta de novo.
 */
export function useCamera(facing: Facing, enabled = true) {
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [error, setError] = useState<CameraError | null>(null);
  const [attempt, setAttempt] = useState(0);
  const current = useRef<MediaStream | null>(null);

  const stop = useCallback(() => {
    stopStream(current.current);
    current.current = null;
    setStream(null);
  }, []);

  useEffect(() => {
    if (!enabled) {
      setError(null);
      return;
    }
    let cancelled = false;
    setError(null);
    void openCamera(facing, { isSecureContext: window.isSecureContext, mediaDevices: navigator.mediaDevices })
      .then(({ stream: opened, error: failure }) => {
        if (cancelled) {
          stopStream(opened);
          return;
        }
        current.current = opened;
        setStream(opened);
        setError(failure);
      });
    return () => {
      cancelled = true;
      stopStream(current.current);
      current.current = null;
      setStream(null);
    };
  }, [facing, enabled, attempt]);

  useEffect(() => {
    if (!enabled) return;
    const onVisible = () => {
      if (document.visibilityState !== "visible") return;
      const tracks = current.current?.getTracks() ?? [];
      if (current.current && tracks.some((track) => track.readyState === "ended")) setAttempt((n) => n + 1);
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [enabled]);

  useWakeLock(enabled && stream !== null);

  return { stream, error, stop };
}

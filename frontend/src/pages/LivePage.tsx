import { useCallback, useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { Camera, CircleAlert, Play, Square, SwitchCamera } from "lucide-react";
import { Button } from "@/components/ui/button";
import { PoseOverlay, type PoseSnapshot } from "@/components/PoseOverlay";
import {
  applyFeedback, dropPending, initialStability, liveView, setsView, stabilizeExercise, type FeedbackBySet,
} from "@/hooks/liveView";
import { SetFeedbackView } from "@/components/SetFeedbackView";
import { CAMERA_MESSAGES, useCamera } from "@/hooks/useCamera";
import {
  connectLive, liveUrl,
  type Facing, type LiveConnection, type LiveSet, type LiveConnectionState, type LiveReadyMessage, type LiveStateMessage,
} from "@/services/liveClient";

const BUSY_MESSAGE = "Outra pessoa está usando o treino ao vivo agora. Tente em instantes.";
type ConnectionView = LiveConnectionState | "idle";

export function LivePage() {
  const [running, setRunning] = useState(false);
  const [facing, setFacing] = useState<Facing>("user");
  const [conn, setConn] = useState<ConnectionView>("idle");
  const [liveState, setLiveState] = useState<LiveStateMessage | null>(null);
  const [serverError, setServerError] = useState<string | null>(null);
  const [config, setConfig] = useState<LiveReadyMessage | null>(null);
  const [aspect, setAspect] = useState(3 / 4);
  const [stopping, setStopping] = useState(false);
  const [finalSets, setFinalSets] = useState<LiveSet[] | null>(null);
  const [feedback, setFeedback] = useState<FeedbackBySet>({});
  const stoppingRef = useRef(false);
  const lastSets = useRef<LiveSet[]>([]);
  const stability = useRef(initialStability);

  const insecure = typeof window !== "undefined" && !window.isSecureContext;
  const { stream, error: cameraError } = useCamera(facing, running);
  const video = useRef<HTMLVideoElement>(null);
  const poseRef = useRef<PoseSnapshot | null>(null);
  const connection = useRef<LiveConnection | null>(null);

  // Sessão no servidor: abre ao começar (ou ao trocar de câmera) e fecha ao parar.
  useEffect(() => {
    if (!running) return;
    setConn("connecting");
    setLiveState(null);
    setServerError(null);
    setConfig(null);
    setFinalSets(null);
    setFeedback({});
    lastSets.current = [];
    stability.current = initialStability;
    poseRef.current = null;
    const live = connectLive(liveUrl(window.location), {
      onOpen: () => setConn("open"),
      onMessage: (message) => {
        if (message.type === "ready") setConfig(message);
        else if (message.type === "pose") poseRef.current = { landmarks: message.landmarks, receivedAt: performance.now() };
        else if (message.type === "state") {
          lastSets.current = message.sets;
          const stable = stabilizeExercise(stability.current, message, performance.now());
          stability.current = stable.stability;
          setLiveState(stable.state);
        }
        else if (message.type === "feedback") setFeedback((current) => applyFeedback(current, message));
        else if (message.type === "error") {
          setFeedback(dropPending);
          setServerError(message.code === "BUSY" ? BUSY_MESSAGE : message.message);
          setRunning(false);
        }
      },
      onClose: () => {
        setFeedback(dropPending);
        if (stoppingRef.current) return;
        setConn((current) => (current === "error" ? current : "closed"));
        setRunning(false);
      },
      onError: () => {
        setFeedback(dropPending);
        if (stoppingRef.current) return;
        setConn("error");
        setRunning(false);
      },
    });
    live.start(facing);
    connection.current = live;
    return () => {
      live.stop();
      connection.current = null;
      poseRef.current = null;
    };
  }, [running, facing]);

  // Mostra a câmera no vídeo e a mantém tocando ao voltar para a aba.
  useEffect(() => {
    const element = video.current;
    if (!element) return;
    element.srcObject = stream;
    if (!stream) return;
    void element.play().catch(() => undefined);
    const resume = () => {
      if (document.visibilityState === "visible") void element.play().catch(() => undefined);
    };
    document.addEventListener("visibilitychange", resume);
    return () => document.removeEventListener("visibilitychange", resume);
  }, [stream]);

  // Captura: um quadro JPEG por vez, limitado ao ritmo pedido pelo servidor.
  useEffect(() => {
    const element = video.current;
    if (!stream || !config || !element || stopping) return;
    const canvas = document.createElement("canvas");
    const context = canvas.getContext("2d");
    if (!context) return;
    const interval = 1000 / config.target_fps;
    let stopped = false;
    let inFlight = false;
    let nextDue = 0;
    let lastT = -Infinity;
    let useMediaTime: boolean | null = null;
    let handle = 0;
    let timer = 0;

    const capture = (now: number, mediaTime?: number) => {
      if (stopped || inFlight || document.visibilityState === "hidden") return;
      if (element.readyState < 2 || !element.videoWidth) return;
      if (now < nextDue - 8) return;
      nextDue = now - nextDue > interval ? now + interval : nextDue + interval;
      if (useMediaTime === null) useMediaTime = typeof mediaTime === "number" && mediaTime > 0;
      const tMs = useMediaTime && mediaTime ? mediaTime * 1000 : now;
      if (tMs <= lastT) return;
      lastT = tMs;

      const scale = Math.min(1, config.max_side / Math.max(element.videoWidth, element.videoHeight));
      canvas.width = Math.max(1, Math.round(element.videoWidth * scale));
      canvas.height = Math.max(1, Math.round(element.videoHeight * scale));
      // O quadro enviado nunca é espelhado; o espelho é só visual, na tela.
      context.drawImage(element, 0, 0, canvas.width, canvas.height);
      inFlight = true;
      canvas.toBlob((blob) => {
        if (!blob || !connection.current) {
          inFlight = false;
          return;
        }
        void connection.current.sendFrame(tMs, blob).finally(() => { inFlight = false; });
      }, "image/jpeg", config.jpeg_quality);
    };

    const withCallback = element as HTMLVideoElement & {
      requestVideoFrameCallback?: (cb: (now: number, metadata: { mediaTime: number }) => void) => number;
      cancelVideoFrameCallback?: (id: number) => void;
    };
    if (withCallback.requestVideoFrameCallback) {
      const loop = (now: number, metadata: { mediaTime: number }) => {
        if (stopped) return;
        capture(now, metadata.mediaTime);
        handle = withCallback.requestVideoFrameCallback!(loop);
      };
      handle = withCallback.requestVideoFrameCallback(loop);
    } else {
      timer = window.setInterval(() => capture(performance.now()), interval);
    }
    return () => {
      stopped = true;
      withCallback.cancelVideoFrameCallback?.(handle);
      window.clearInterval(timer);
    };
  }, [stream, config, stopping]);

  const start = useCallback(() => setRunning(true), []);
  // Parar: pede o fechamento da série ao servidor e espera o resumo (até ~3 s).
  const stop = useCallback(async () => {
    const live = connection.current;
    if (!live || stoppingRef.current) {
      setRunning(false);
      return;
    }
    stoppingRef.current = true;
    setStopping(true);
    const closed = await live.finish(3000);
    setFinalSets(closed ? closed.sets : lastSets.current);
    setFeedback(dropPending);
    stoppingRef.current = false;
    setStopping(false);
    setRunning(false);
    setConn("idle");
    setLiveState(null);
    setConfig(null);
  }, []);

  const view = useMemo(
    () => liveView(liveState, conn === "idle" ? "open" : conn),
    [liveState, conn],
  );
  const problem = serverError ?? (insecure ? CAMERA_MESSAGES.insecure : cameraError ? CAMERA_MESSAGES[cameraError] : null);
  const shownSets = finalSets ? setsView(finalSets) : view.sets;
  const connectionFailed = !serverError && (conn === "error" || conn === "closed");
  const idle = !stopping && conn === "idle" || !running && !connectionFailed && !serverError;

  return (
    <div className="live">
      <header className="live__intro">
        <h1>Treino ao vivo</h1>
        <p className="live__beta" role="note"><strong>Beta.</strong> Em teste: a contagem ao vivo ainda pode errar.</p>
      </header>

      {problem && (
        <div className="notice notice--error" role="alert">
          <CircleAlert aria-hidden="true" />
          <div><p>{problem}</p></div>
        </div>
      )}

      <div className="live__grid">
        <div className="live__stage viewfinder">
          <div
            className="live__frame"
            data-mirrored={facing === "user" || undefined}
            style={{ "--ar": aspect } as CSSProperties}
          >
            <video
              ref={video}
              className="live__video"
              muted
              playsInline
              aria-label="Imagem da sua câmera"
              onLoadedMetadata={(event) => {
                const { videoWidth, videoHeight } = event.currentTarget;
                if (videoWidth && videoHeight) setAspect(videoWidth / videoHeight);
              }}
            />
            <PoseOverlay poseRef={poseRef} className="live__overlay" />
            {!stream && (
              <div className="live__placeholder">
                <Camera aria-hidden="true" />
                <p>{running ? "Abrindo a câmera…" : "A câmera aparece aqui"}</p>
              </div>
            )}
          </div>
        </div>

        <aside className="live__panel" aria-label="Treino">
          <div className="live__status" role="status" aria-live="polite">
            {stopping ? (
              <>
                <p className="live__headline">Finalizando…</p>
                <p className="live__detail">Fechando a sua última série</p>
              </>
            ) : idle && !problem ? (
              finalSets ? (
                <>
                  <p className="live__headline">Treino encerrado</p>
                  <p className="live__detail">
                    {finalSets.length > 0 ? "Veja as suas séries abaixo." : "Nenhuma série foi registrada."}
                  </p>
                </>
              ) : (
                <>
                  <p className="live__headline">Pronto para começar</p>
                  <p className="live__detail">Apoie o aparelho e fique de corpo inteiro no quadro.</p>
                </>
              )
            ) : !problem || connectionFailed ? (
              <>
                <p className="live__headline">{view.headline}</p>
                {view.count !== null && (
                  <p className="live__count" aria-label={`${view.count} repetições`}>{view.count}</p>
                )}
                <p className="live__detail">{view.detail}</p>
                {view.tip && <p className="live__tip">{view.tip}</p>}
              </>
            ) : null}
          </div>

          <div className="live__actions">
            {running ? (
              <Button type="button" variant="outline" size="lg" onClick={() => void stop()} disabled={stopping}>
                <Square aria-hidden="true" /> Parar
              </Button>
            ) : (
              <Button type="button" size="lg" onClick={start} disabled={insecure}>
                <Play aria-hidden="true" /> Começar
              </Button>
            )}
            <Button
              type="button"
              variant="ghost"
              size="lg"
              onClick={() => setFacing((current) => (current === "user" ? "environment" : "user"))}
            >
              <SwitchCamera aria-hidden="true" /> Trocar câmera
            </Button>
          </div>

          {shownSets.length > 0 && (
            <section className="live__sets" aria-labelledby="live-sets-title">
              <h2 id="live-sets-title">Séries</h2>
              <ul role="list">
                {shownSets.map((set) => (
                  <li key={set.label}>
                    <span>{set.label}</span><strong>{set.reps}</strong>
                    <SetFeedbackView feedback={feedback[set.index]} />
                  </li>
                ))}
              </ul>
            </section>
          )}
        </aside>
      </div>
    </div>
  );
}

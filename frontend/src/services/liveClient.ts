/** Cliente WebSocket do treino ao vivo (live/1). Só transporte: nenhuma análise acontece aqui. */

export type Facing = "user" | "environment";
export type ExerciseId = "squats" | "bicep_curls" | "jumping_jacks";
export type LiveStateName = "waiting" | "active" | "rest" | "no_person";
export type LiveConnectionState = "connecting" | "open" | "closed" | "error";

export interface LiveSet {
  index: number;
  exercise: ExerciseId | null;
  repetitions: number | null;
  duration_s: number;
}

export interface LiveReadyMessage {
  type: "ready"; protocol: string; max_side: number; target_fps: number; jpeg_quality: number;
}
export interface LivePoseMessage {
  type: "pose"; t: number; landmarks: [number, number, number][] | null;
}
export interface LiveStateMessage {
  type: "state";
  t: number;
  state: LiveStateName;
  exercise: ExerciseId | null;
  repetitions: number | null;
  current_set: { index: number; elapsed_s: number } | null;
  rest_elapsed_s: number | null;
  sets: LiveSet[];
  tip: string | null;
  measured_fps: number | null;
}
export interface LiveErrorMessage { type: "error"; code: string; message: string }
export interface LiveClosedMessage { type: "closed"; sets: LiveSet[] }
/** Avaliação experimental do LLM para uma série mantida (docs/live_contract_v1.md). */
export interface LiveFeedbackMessage {
  type: "feedback";
  set: number;
  status: "pending" | "success" | "error";
  summary?: string | null;
  points?: { level: "ok" | "attention" | "risk"; title: string; detail: string }[];
  model?: string | null;
  message?: string;
}
export type LiveMessage =
  | LiveReadyMessage | LivePoseMessage | LiveStateMessage | LiveErrorMessage | LiveClosedMessage
  | LiveFeedbackMessage;

const MESSAGE_TYPES = new Set(["ready", "pose", "state", "error", "closed", "feedback"]);
/** Acima disso o quadro é pulado: melhor perder um quadro do que atrasar todos. */
export const MAX_BUFFERED_BYTES = 2_000_000;

/** 8 bytes float64 little-endian (instante em ms) seguidos do JPEG. */
export function encodeFrame(tMs: number, jpeg: ArrayBuffer): ArrayBuffer {
  const out = new ArrayBuffer(8 + jpeg.byteLength);
  new DataView(out).setFloat64(0, tMs, true);
  new Uint8Array(out, 8).set(new Uint8Array(jpeg));
  return out;
}

export function parseServerMessage(raw: string): LiveMessage | null {
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return null;
  }
  if (typeof data !== "object" || data === null || Array.isArray(data)) return null;
  const type = (data as { type?: unknown }).type;
  if (typeof type !== "string" || !MESSAGE_TYPES.has(type)) return null;
  return data as LiveMessage;
}

/** Mesma origem da página; wss em páginas https. */
export function liveUrl(location: { protocol: string; host: string }): string {
  return `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/v1/live`;
}

export interface LiveHandlers {
  onOpen?: () => void;
  onMessage: (message: LiveMessage) => void;
  onClose: () => void;
  onError: () => void;
}

export interface LiveConnection {
  start(facing: Facing): void;
  /** Devolve false quando o quadro foi pulado (fila cheia ou conexão fechada). */
  sendFrame(tMs: number, jpeg: Blob): Promise<boolean>;
  /** Pede o fim da sessão e espera o `closed` do servidor (ou o limite de tempo). */
  finish(timeoutMs?: number): Promise<LiveClosedMessage | null>;
  stop(): void;
}

export function connectLive(
  url: string,
  handlers: LiveHandlers,
  WebSocketImpl: typeof WebSocket = WebSocket,
): LiveConnection {
  const socket = new WebSocketImpl(url);
  socket.binaryType = "arraybuffer";
  let pendingStart: string | null = null;
  let released = false;
  let waiting: ((closed: LiveClosedMessage | null) => void) | null = null;

  const OPEN = 1;
  socket.onopen = () => {
    if (released) return;
    if (pendingStart) {
      socket.send(pendingStart);
      pendingStart = null;
    }
    handlers.onOpen?.();
  };
  socket.onmessage = (event) => {
    if (released || typeof event.data !== "string") return;
    const message = parseServerMessage(event.data);
    if (message?.type === "closed" && waiting) waiting(message);
    if (message) handlers.onMessage(message);
  };
  socket.onclose = () => {
    if (waiting) waiting(null);
    if (!released) handlers.onClose();
  };
  socket.onerror = () => {
    if (!released) handlers.onError();
  };

  return {
    start(facing) {
      const text = JSON.stringify({ type: "start", protocol: "live/1", facing });
      if (socket.readyState === OPEN) socket.send(text);
      else pendingStart = text;
    },
    async sendFrame(tMs, jpeg) {
      if (released || socket.readyState !== OPEN || socket.bufferedAmount > MAX_BUFFERED_BYTES) return false;
      const bytes = await jpeg.arrayBuffer();
      if (released || socket.readyState !== OPEN || socket.bufferedAmount > MAX_BUFFERED_BYTES) return false;
      socket.send(encodeFrame(tMs, bytes));
      return true;
    },
    finish(timeoutMs = 3000) {
      if (released) return Promise.resolve(null);
      return new Promise<LiveClosedMessage | null>((resolve) => {
        const done = (closed: LiveClosedMessage | null) => {
          if (!waiting) return;
          waiting = null;
          clearTimeout(timer);
          released = true;
          socket.close();
          resolve(closed);
        };
        const timer = setTimeout(() => done(null), timeoutMs);
        waiting = done;
        if (socket.readyState === OPEN) socket.send(JSON.stringify({ type: "stop" }));
        else done(null);
      });
    },
    stop() {
      if (released) return;
      if (socket.readyState === OPEN) socket.send(JSON.stringify({ type: "stop" }));
      released = true;
      socket.close();
    },
  };
}

import type { AnalysisOutcome } from "../types/api.ts";

/** Limites do contrato REST v1 (docs/api_contract.md). A API valida de novo. */
export const MAX_VIDEO_MIB = 100;
export const MAX_VIDEO_BYTES = MAX_VIDEO_MIB * 1024 ** 2;
export const MAX_VIDEO_SECONDS = 30;

export interface FileLike {
  name: string;
  type: string;
  size: number;
}

/** Checagem superficial: extensão, MIME declarado e tamanho. Não prova que o vídeo é válido. */
export function checkVideoFile(file: FileLike): string | null {
  const supportedName = /\.(mp4|mov)$/i.test(file.name);
  const supportedType = ["", "video/mp4", "video/quicktime", "application/octet-stream"].includes(file.type.toLowerCase());
  if (!supportedName || !supportedType) {
    return "Escolha um vídeo MP4 ou MOV.";
  }
  if (file.size <= 0) return "O arquivo está vazio. Escolha outro vídeo.";
  if (file.size > MAX_VIDEO_BYTES) return `O vídeo passa de ${MAX_VIDEO_MIB} MB. Escolha um arquivo menor.`;
  return null;
}

/** Duração lida pelo navegador; desconhecida não bloqueia, a API confere. */
export function checkVideoDuration(seconds: number): string | null {
  if (!Number.isFinite(seconds)) return null;
  if (seconds > MAX_VIDEO_SECONDS) {
    return `O vídeo tem ${formatSeconds(seconds)}. Envie um trecho de até ${MAX_VIDEO_SECONDS} s.`;
  }
  return null;
}

export function formatSeconds(seconds: number): string {
  return `${seconds.toLocaleString("pt-BR", { maximumFractionDigits: 1 })} s`;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024 ** 2) return `${Math.max(1, Math.round(bytes / 1024)).toLocaleString("pt-BR")} KB`;
  return `${(bytes / 1024 ** 2).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} MB`;
}

export type AnalysisState =
  | { phase: "empty" }
  /** Arquivo recusado antes da prévia (formato, vazio ou tamanho). */
  | { phase: "rejected"; id: number; name: string; error: string }
  | { phase: "ready"; id: number; file: File; duration: number | null; error: string | null }
  | { phase: "processing"; id: number; file: File; duration: number | null }
  | { phase: "done"; id: number; file: File; duration: number | null; outcome: AnalysisOutcome }
  | { phase: "failed"; id: number; file: File; duration: number | null; error: string };

export type AnalysisAction =
  | { type: "select"; file: File }
  | { type: "reject"; error: string }
  | { type: "clear" }
  /** Descarta o resultado e mantém arquivo e duração, para analisar de novo. */
  | { type: "reset" }
  | { type: "duration"; id: number; seconds: number }
  | { type: "start"; id: number }
  | { type: "succeed"; id: number; outcome: AnalysisOutcome }
  | { type: "fail"; id: number; error: string };

export const initialAnalysisState: AnalysisState = { phase: "empty" };

let nextId = 1;

export function analysisReducer(state: AnalysisState, action: AnalysisAction): AnalysisState {
  switch (action.type) {
    case "select": {
      // Trocar de arquivo descarta prévia, resultado e erro anteriores.
      if (state.phase === "processing") return state;
      const id = nextId++;
      const error = checkVideoFile(action.file);
      if (error) return { phase: "rejected", id, name: action.file.name, error };
      return { phase: "ready", id, file: action.file, duration: null, error: null };
    }
    case "reject":
      if (state.phase === "processing") return state;
      return { phase: "rejected", id: nextId++, name: "", error: action.error };
    case "clear":
      return state.phase === "processing" ? state : initialAnalysisState;
    case "reset":
      if (state.phase !== "done" && state.phase !== "failed") return state;
      return { phase: "ready", id: nextId++, file: state.file, duration: state.duration,
        error: state.duration === null ? null : checkVideoDuration(state.duration) };
    case "duration":
      if (state.phase !== "ready" || state.id !== action.id) return state;
      return { ...state, duration: Number.isFinite(action.seconds) ? action.seconds : null,
        error: checkVideoDuration(action.seconds) };
    case "start":
      if (!canAnalyze(state) || state.id !== action.id) return state;
      return { phase: "processing", id: state.id, file: state.file, duration: state.duration };
    case "succeed":
      // Respostas de uma seleção antiga são ignoradas.
      if (state.phase !== "processing" || state.id !== action.id) return state;
      return { phase: "done", id: state.id, file: state.file, duration: state.duration, outcome: action.outcome };
    case "fail":
      if (state.phase !== "processing" || state.id !== action.id) return state;
      return { phase: "failed", id: state.id, file: state.file, duration: state.duration, error: action.error };
  }
}

export function canAnalyze(
  state: AnalysisState,
): state is Extract<AnalysisState, { phase: "ready" | "failed" }> {
  return (state.phase === "ready" && state.error === null) || state.phase === "failed";
}

/** Cria e revoga a URL de prévia; só uma fica viva por vez. */
export function createPreviewUrls(
  create: (file: File) => string = URL.createObjectURL,
  revoke: (url: string) => void = URL.revokeObjectURL,
) {
  let current: string | null = null;
  return {
    show(file: File | null): string | null {
      if (current) revoke(current);
      current = file ? create(file) : null;
      return current;
    },
    dispose() {
      if (current) revoke(current);
      current = null;
    },
  };
}

const unclearExercise = {
  title: "Não reconhecemos o exercício",
  hint: "Grave um exercício por vídeo, de frente ou de lado.",
};

const unavailable = {
  title: "A análise está indisponível agora",
  hint: "Aguarde um pouco e tente de novo.",
};

const unreadableVideo = {
  title: "Não conseguimos abrir o vídeo",
  hint: "Escolha outro vídeo ou grave de novo pela câmera do celular.",
};

const ERROR_TEXT: Record<string, { title: string; hint: string }> = {
  EMPTY_UPLOAD: { title: "O arquivo está vazio", hint: "Escolha um vídeo da sua galeria e tente de novo." },
  FILE_TOO_LARGE: { title: "O arquivo é grande demais", hint: "Escolha um trecho mais curto do exercício." },
  UNSUPPORTED_FORMAT: { title: "Este formato de vídeo não abre aqui", hint: "Escolha um vídeo em MP4 ou MOV." },
  INVALID_REQUEST: { title: "Não conseguimos receber o vídeo", hint: "Escolha um vídeo por vez e tente de novo." },
  INVALID_PATH: unreadableVideo,
  INVALID_VIDEO: unreadableVideo,
  VIDEO_TOO_LONG: { title: "O vídeo é longo demais", hint: `Envie um trecho de até ${MAX_VIDEO_SECONDS} segundos.` },
  INSUFFICIENT_POSE: {
    title: "Não encontramos uma pessoa com clareza",
    hint: "Afaste um pouco o celular e grave com o corpo inteiro no quadro e boa luz.",
  },
  UNSUPPORTED_FPS: {
    title: "O registro do movimento está difícil de ler",
    hint: "Grave de novo no modo normal de vídeo da câmera do celular.",
  },
  UNSUPPORTED_TIMING: {
    title: "Não conseguimos acompanhar o ritmo do vídeo",
    hint: "Grave de novo no modo normal de vídeo e envie o arquivo original da câmera.",
  },
  UNRELIABLE_TIMESTAMPS: {
    title: "Não conseguimos acompanhar o movimento no vídeo",
    hint: "Escolha a gravação original, direto da câmera do celular.",
  },
  POSE_FAILURE: { title: "Não conseguimos ler os movimentos", hint: "Tente de novo. Se precisar, escolha outro vídeo." },
  NO_ELIGIBLE_WINDOWS: {
    title: "O exercício ficou difícil de reconhecer",
    hint: "Grave de 5 a 20 segundos com o corpo inteiro visível.",
  },
  NO_STRICT_MAJORITY: unclearExercise,
  TIED_VOTES: unclearExercise,
  BACKEND_NOT_READY: unavailable,
  MODEL_UNAVAILABLE: unavailable,
  SERVICE_BUSY: { title: "Estamos analisando outro vídeo", hint: "Aguarde um pouco e tente de novo." },
  INTERNAL_ERROR: { title: "A análise foi interrompida", hint: "Tente de novo. Se precisar, escolha outro vídeo." },
};

/** Usa o código da API para escolher o texto e a próxima ação. */
export function describeApiError(message: string, fileName?: string) {
  const code = /^\[([A-Z][A-Z0-9_]*)\]/.exec(message)?.[1] ?? null;
  // A API usa UNSUPPORTED_FORMAT também quando um .mp4/.mov não tem contêiner legível.
  // Como a extensão já foi aceita aqui, o problema é o conteúdo do arquivo.
  const corrupted = code === "UNSUPPORTED_FORMAT" && fileName !== undefined && /\.(mp4|mov)$/i.test(fileName);
  const known = corrupted ? unreadableVideo : code ? ERROR_TEXT[code] : undefined;
  return {
    code,
    title: known?.title ?? "A análise não foi concluída",
    hint: known?.hint ?? "Tente de novo ou escolha outro vídeo.",
  };
}

/** Aproxima dois segundos de análise por segundo de vídeo (10 a 60 s). */
export function estimateAnalysisSeconds(duration: number | null): number | null {
  if (duration === null || !Number.isFinite(duration) || duration <= 0) return null;
  return Math.min(60, Math.max(10, Math.ceil(duration * 2 / 5) * 5));
}

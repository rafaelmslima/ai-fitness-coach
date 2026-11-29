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
  if (file.size > MAX_VIDEO_BYTES) return `O vídeo passa de ${MAX_VIDEO_MIB} MiB. Escolha um arquivo menor.`;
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
  return `${(bytes / 1024 ** 2).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} MiB`;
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

const ERROR_TEXT: Record<string, { title: string; hint: string }> = {
  EMPTY_UPLOAD: { title: "O arquivo chegou vazio", hint: "Escolha o vídeo de novo." },
  FILE_TOO_LARGE: { title: "O vídeo é grande demais", hint: `Envie um MP4 de até ${MAX_VIDEO_MIB} MiB.` },
  UNSUPPORTED_FORMAT: { title: "Formato não suportado", hint: "Envie um arquivo MP4." },
  INVALID_REQUEST: { title: "O envio não foi aceito", hint: "Escolha o vídeo de novo." },
  INVALID_VIDEO: { title: "Não foi possível ler o vídeo", hint: "Grave de novo ou exporte o vídeo em MP4." },
  VIDEO_TOO_LONG: { title: "O vídeo é longo demais", hint: `Envie um trecho de até ${MAX_VIDEO_SECONDS} s.` },
  INSUFFICIENT_POSE: { title: "O corpo não apareceu o suficiente", hint: "Grave com o corpo inteiro no quadro e boa luz." },
  UNSUPPORTED_FPS: {
    title: "A taxa de quadros do vídeo não é suportada",
    hint: "Grave de novo com uma taxa de quadros mais alta. Se a câmera oferecer a opção, selecione 30 FPS.",
  },
  UNSUPPORTED_TIMING: {
    title: "O ritmo dos quadros do vídeo é irregular",
    hint: "O modo estrito requer 30 FPS constantes. Grave com essa opção ou use o modo de análise padrão.",
  },
  UNRELIABLE_TIMESTAMPS: {
    title: "Os tempos dos quadros do vídeo estão inconsistentes",
    hint: "Envie o arquivo original da câmera, sem editar nem converter.",
  },
  POSE_FAILURE: { title: "A detecção de pose falhou", hint: "Tente de novo. Se continuar, envie outro vídeo." },
  NO_ELIGIBLE_WINDOWS: {
    title: "Não houve trechos suficientes para classificar",
    hint: "Grave pelo menos alguns segundos do exercício, com o corpo inteiro visível o tempo todo.",
  },
  NO_STRICT_MAJORITY: {
    title: "O exercício não pôde ser identificado com segurança",
    hint: "Grave um único exercício do início ao fim, sem trocar de movimento.",
  },
  TIED_VOTES: {
    title: "O exercício não pôde ser identificado com segurança",
    hint: "Grave um único exercício do início ao fim, sem trocar de movimento.",
  },
  BACKEND_NOT_READY: { title: "A análise ainda não está disponível", hint: "O modelo não está pronto no servidor." },
  MODEL_UNAVAILABLE: { title: "O modelo não está disponível", hint: "Tente de novo mais tarde." },
  SERVICE_BUSY: { title: "O servidor está ocupado", hint: "Aguarde um pouco e tente de novo." },
  INTERNAL_ERROR: { title: "A análise falhou", hint: "Tente de novo. Se continuar, envie outro vídeo." },
};

/** Separa o prefixo [CODE] da mensagem da API e sugere o próximo passo. */
export function describeApiError(message: string) {
  const match = /^\[([A-Z][A-Z0-9_]*)\]\s*/.exec(message);
  const code = match?.[1] ?? null;
  const text = match ? message.slice(match[0].length).trim() || message : message;
  const known = code ? ERROR_TEXT[code] : undefined;
  return {
    code,
    text,
    title: known?.title ?? "A análise não foi concluída",
    hint: known?.hint ?? "Tente de novo ou escolha outro vídeo.",
  };
}

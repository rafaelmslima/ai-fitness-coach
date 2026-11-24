import type { AnalysisOutcome, Exercise } from "../types/api.ts";
import { describeApiError, formatSeconds } from "./analysisState.ts";

/** Converte AnalysisOutcome no que a tela mostra. null vira "Indisponível", nunca zero. */

export const UNAVAILABLE = "Indisponível";

export const EXERCISE_NAMES: Record<Exercise, string> = {
  squats: "Agachamento",
  bicep_curls: "Rosca bíceps",
  jumping_jacks: "Polichinelo",
};

/** Falhas do servidor que podem passar com uma nova tentativa do mesmo vídeo. */
const RETRYABLE_CODES = new Set([
  "SERVICE_BUSY", "MODEL_UNAVAILABLE", "BACKEND_NOT_READY", "INTERNAL_ERROR", "POSE_FAILURE",
]);

/** Avisos da API chegam como "[CODIGO] texto"; a tela mostra só o texto. */
export function cleanWarning(warning: string): string {
  return warning.replace(/^\[[A-Z][A-Z0-9_]*\]\s*/, "") || warning;
}

export interface ResultMetric {
  id: "confidence" | "duration" | "frames";
  label: string;
  /** Texto pronto para exibir; "Indisponível" quando o campo é null. */
  value: string;
  available: boolean;
  note: string;
  /** Fração 0–1 para o medidor; só existe para confiança disponível. */
  fraction?: number;
}

export type ResultView =
  | {
      kind: "success";
      demo: boolean;
      exercise: Exercise;
      exerciseName: string;
      repetitions: { available: boolean; value: string; unit: string };
      metrics: ResultMetric[];
      warnings: string[];
      message: string;
    }
  | {
      kind: "error";
      demo: boolean;
      title: string;
      text: string;
      hint: string;
      code: string | null;
      httpStatus: number;
      retryable: boolean;
      warnings: string[];
    };

export function formatConfidence(value: number): string {
  return `${Math.round(value * 100)}%`;
}

export function buildResultView({ result, mode, httpStatus }: AnalysisOutcome): ResultView {
  const demo = mode === "demo";

  if (result.status === "error" || result.exercise === null) {
    const error = describeApiError(result.message);
    return {
      kind: "error", demo, title: error.title, text: error.text, hint: error.hint, code: error.code,
      httpStatus, retryable: error.code !== null && RETRYABLE_CODES.has(error.code), warnings: result.warnings.map(cleanWarning),
    };
  }

  const reps = result.repetitions;
  return {
    kind: "success",
    demo,
    exercise: result.exercise,
    exerciseName: EXERCISE_NAMES[result.exercise],
    repetitions: {
      available: reps !== null,
      value: reps === null ? UNAVAILABLE : reps.toLocaleString("pt-BR"),
      unit: reps === 1 ? "repetição" : "repetições",
    },
    metrics: [
      {
        id: "confidence",
        label: "Confiança da classificação",
        available: result.confidence !== null,
        value: result.confidence === null ? UNAVAILABLE : formatConfidence(result.confidence),
        note: "Quanto o modelo confia em qual exercício é. Não avalia a execução.",
        ...(result.confidence !== null && { fraction: result.confidence }),
      },
      {
        id: "duration",
        label: "Duração do vídeo",
        available: result.duration_seconds !== null,
        value: result.duration_seconds === null ? UNAVAILABLE : formatSeconds(result.duration_seconds),
        note: "Tempo do vídeo enviado, não do processamento.",
      },
      {
        id: "frames",
        label: "Quadros processados",
        available: result.processed_frames !== null,
        value: result.processed_frames === null ? UNAVAILABLE : result.processed_frames.toLocaleString("pt-BR"),
        note: "Quadros do vídeo que passaram pela análise.",
      },
    ],
    warnings: result.warnings.map(cleanWarning),
    message: result.message,
  };
}

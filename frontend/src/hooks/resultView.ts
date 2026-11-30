import type { AnalysisOutcome, Exercise } from "../types/api.ts";
import { describeApiError } from "./analysisState.ts";

export const EXERCISE_NAMES: Record<Exercise, string> = {
  squats: "Agachamento",
  bicep_curls: "Rosca bíceps",
  jumping_jacks: "Polichinelo",
};

/** Falhas do servidor que podem passar com uma nova tentativa do mesmo vídeo. */
const RETRYABLE_CODES = new Set([
  "SERVICE_BUSY", "MODEL_UNAVAILABLE", "BACKEND_NOT_READY", "INTERNAL_ERROR", "POSE_FAILURE",
]);

const COUNT_TIP_CODES = new Set(["TIP_COUNT_UNAVAILABLE", "TIP_CURL_SIDE_VIEW"]);
const DEFAULT_COUNT_TIP =
  "Comece e termine na posição inicial, com uma pausa. Mantenha o corpo inteiro no quadro.";

/** Só mensagens destinadas à pessoa entram na tela. */
function visibleTips(warnings: string[], countMissing: boolean): string[] {
  const tips = warnings.flatMap((warning) => {
    const match = /^\[((?:TIP|INFO)_[A-Z0-9_]+)\]\s+(.+)$/.exec(warning.trim());
    return match ? [{ code: match[1], text: match[2] }] : [];
  });
  const firstTips = tips.slice(0, 3);
  if (countMissing && !firstTips.some(({ code }) => COUNT_TIP_CODES.has(code))) {
    return [DEFAULT_COUNT_TIP, ...firstTips.slice(0, 2).map(({ text }) => text)];
  }
  return firstTips.map(({ text }) => text);
}

export type ResultView =
  | {
      kind: "success";
      demo: boolean;
      exercise: Exercise;
      exerciseName: string;
      repetitions: { value: string; unit: string } | null;
      tips: string[];
    }
  | {
      kind: "error";
      demo: boolean;
      title: string;
      hint: string;
      retryable: boolean;
      tips: string[];
    };

export function buildResultView({ result, mode }: AnalysisOutcome, fileName?: string): ResultView {
  const demo = mode === "demo";

  if (result.status === "error" || result.exercise === null) {
    const error = describeApiError(result.message, fileName);
    return {
      kind: "error", demo, title: error.title, hint: error.hint,
      retryable: error.code !== null && RETRYABLE_CODES.has(error.code),
      tips: visibleTips(result.warnings, false),
    };
  }

  const reps = result.repetitions;
  return {
    kind: "success",
    demo,
    exercise: result.exercise,
    exerciseName: EXERCISE_NAMES[result.exercise],
    repetitions: reps === null ? null : {
      value: reps.toLocaleString("pt-BR"),
      unit: reps === 1 ? "repetição" : "repetições",
    },
    tips: visibleTips(result.warnings, reps === null),
  };
}

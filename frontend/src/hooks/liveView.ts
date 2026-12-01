import type { ExerciseId, LiveConnectionState, LiveSet, LiveStateMessage } from "../services/liveClient.ts";

/** Textos da tela ao vivo. Puro: só traduz o que o servidor já decidiu. */

export interface LiveView {
  headline: string;
  detail: string;
  count: number | null;
  sets: { label: string; reps: string }[];
  tip: string | null;
}

export const EXERCISE_NAMES: Record<ExerciseId, string> = {
  squats: "Agachamento",
  bicep_curls: "Rosca bíceps",
  jumping_jacks: "Polichinelo",
};

const TIPS: Record<string, string> = {
  TIP_STEP_BACK: "Afaste um pouco o aparelho para aparecer de corpo inteiro.",
  TIP_CURL_SIDE_VIEW: "Na rosca bíceps, fique de lado para a câmera.",
};

function clock(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

function exerciseName(id: ExerciseId | null): string {
  return id ? (EXERCISE_NAMES[id] ?? "Exercício") : "Exercício";
}

function repsText(reps: number | null): string {
  if (reps === null) return "Contagem indisponível";
  return `${reps} ${reps === 1 ? "repetição" : "repetições"}`;
}

export function setsView(list: LiveSet[]): LiveView["sets"] {
  return list.map((set) => ({
    label: `Série ${set.index} · ${exerciseName(set.exercise)}`,
    reps: repsText(set.repetitions),
  }));
}

export function liveView(state: LiveStateMessage | null, conn: LiveConnectionState): LiveView {
  const sets = setsView(state?.sets ?? []);
  const view = (headline: string, detail: string, count: number | null = null): LiveView => ({
    headline, detail, count, sets, tip: null,
  });

  if (conn === "error") return view("A análise ao vivo está indisponível agora", "Tente de novo em instantes");
  if (conn === "closed") return view("Conexão encerrada", "Toque em Começar para tentar de novo");
  if (conn === "connecting") return view("Conectando…", "Isso leva só um instante");

  switch (state?.state) {
    case undefined:
    case "waiting":
      return view("Posicione o aparelho", "Fique de corpo inteiro no quadro");
    case "no_person":
      return view("Não estou te vendo", "Fique de corpo inteiro na frente da câmera");
    case "rest":
      return view("Descansando", clock(state.rest_elapsed_s ?? 0));
    case "active": {
      const tip = state.tip ? (TIPS[state.tip] ?? null) : null;
      if (!state.exercise) return { ...view("Reconhecendo o exercício…", "Continue se movimentando"), tip };
      const elapsed = state.current_set ? ` · ${clock(state.current_set.elapsed_s)}` : "";
      const detail = state.repetitions === null
        ? "Contando…"
        : `Série ${state.current_set?.index ?? sets.length + 1}${elapsed}`;
      return { ...view(exerciseName(state.exercise), detail, state.repetitions), tip };
    }
  }
}

/**
 * Nome do exercício só depois de confirmado. O servidor pode indicar um exercício errado nos
 * primeiros segundos da série (ex.: rosca enquanto a pessoa se posiciona para agachar). Para a
 * tela, "Reconhecendo…" é melhor que um nome errado: o nome (e a contagem) só aparecem quando o
 * servidor repete o mesmo exercício por STABLE_MS seguidos dentro da mesma série.
 */
export const STABLE_MS = 2000;

export interface ExerciseStability {
  set: number | null;
  candidate: ExerciseId | null;
  since: number;
}

export const initialStability: ExerciseStability = { set: null, candidate: null, since: 0 };

export function stabilizeExercise(
  previous: ExerciseStability, state: LiveStateMessage, now: number, stableMs = STABLE_MS,
): { stability: ExerciseStability; state: LiveStateMessage } {
  if (state.state !== "active") return { stability: initialStability, state };
  const set = state.current_set?.index ?? null;
  const sameCandidate = previous.set === set && previous.candidate === state.exercise;
  const stability = sameCandidate ? previous : { set, candidate: state.exercise, since: now };
  const confirmed = state.exercise !== null && now - stability.since >= stableMs;
  return {
    stability,
    state: confirmed ? state : { ...state, exercise: null, repetitions: null },
  };
}

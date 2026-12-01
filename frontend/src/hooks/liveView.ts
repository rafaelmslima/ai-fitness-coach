import type {
  ExerciseId, LiveConnectionState, LiveFeedbackMessage, LiveSet, LiveStateMessage,
} from "../services/liveClient.ts";

/** Textos da tela ao vivo. Puro: só traduz o que o servidor já decidiu. */

export interface LiveView {
  headline: string;
  detail: string;
  count: number | null;
  sets: { index: number; label: string; reps: string }[];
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
    index: set.index,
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
      const elapsed = state.current_set ? ` · ${clock(state.current_set.elapsed_s)}` : "";
      const setLine = `Série ${state.current_set?.index ?? sets.length + 1}${elapsed}`;
      if (!state.exercise) {
        // Nome ainda não confirmado, mas a contagem já aparece: a pessoa vê que a série está sendo contada.
        const detail = state.repetitions === null ? "Continue se movimentando" : setLine;
        return { ...view("Reconhecendo o exercício…", detail, state.repetitions), tip };
      }
      const detail = state.repetitions === null ? "Contando…" : setLine;
      return { ...view(exerciseName(state.exercise), detail, state.repetitions), tip };
    }
  }
}

/**
 * Nome do exercício só depois de confirmado. O servidor pode indicar um exercício errado nos
 * primeiros segundos da série (ex.: rosca enquanto a pessoa se posiciona para agachar). Para a
 * tela, "Reconhecendo…" é melhor que um nome errado: o nome só aparece quando o servidor repete o
 * mesmo exercício por STABLE_MS seguidos dentro da mesma série. A contagem passa sempre.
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
    state: confirmed ? state : { ...state, exercise: null },
  };
}

/** Avaliação do LLM por série (experimental). Ausente = o servidor não pediu (LLM desligado). */
export type SetFeedback =
  | { status: "pending" }
  | { status: "success"; summary: string; points: NonNullable<LiveFeedbackMessage["points"]>; model: string | null }
  | { status: "error"; message: string };

export type FeedbackBySet = Record<number, SetFeedback>;

export const FEEDBACK_ERROR = "Não foi possível avaliar esta série agora.";

/** Aplica uma mensagem `feedback`. `pending` nunca desfaz um resultado que já chegou (ordem não garantida). */
export function applyFeedback(current: FeedbackBySet, message: LiveFeedbackMessage): FeedbackBySet {
  if (!Number.isInteger(message.set)) return current;
  if (message.status === "pending") {
    return message.set in current ? current : { ...current, [message.set]: { status: "pending" } };
  }
  if (message.status === "success") {
    const points = Array.isArray(message.points) ? message.points : [];
    if (typeof message.summary !== "string" || !message.summary || points.length === 0) {
      return { ...current, [message.set]: { status: "error", message: FEEDBACK_ERROR } };
    }
    return { ...current, [message.set]: { status: "success", summary: message.summary, points, model: message.model ?? null } };
  }
  if (message.status === "error") {
    return { ...current, [message.set]: { status: "error", message: message.message || FEEDBACK_ERROR } };
  }
  return current;
}

/** Fim da sessão: o servidor descarta o que estava pendente, então a tela também para de esperar. */
export function dropPending(current: FeedbackBySet): FeedbackBySet {
  const entries = Object.entries(current).filter(([, value]) => value.status !== "pending");
  return entries.length === Object.keys(current).length ? current : Object.fromEntries(entries);
}

/** Contrato REST v1: todos os campos estão presentes, inclusive quando null. */
export type Exercise = "squats" | "bicep_curls" | "jumping_jacks";
export type AnalysisMode = "real" | "demo";
export interface AnalysisResult {
  status: "success" | "error";
  exercise: Exercise | null;
  repetitions: number | null;
  confidence: number | null;
  duration_seconds: number | null;
  processed_frames: number | null;
  warnings: string[];
  message: string;
}
export interface HealthResponse {
  status: "ok";
  api_version: "v1";
  analysis_mode: AnalysisMode;
  engine_available: boolean;
}
export interface ExercisesResponse {
  exercises: { id: Exercise; name: string }[];
}
export interface AnalysisOutcome {
  result: AnalysisResult;
  mode: AnalysisMode;
  httpStatus: number;
}

export function isAnalysisResult(value: unknown): value is AnalysisResult {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  const keys = ["status", "exercise", "repetitions", "confidence", "duration_seconds",
    "processed_frames", "warnings", "message"];
  if (Object.keys(v).length !== keys.length || keys.some((key) => !(key in v))) return false;
  const numberOrNull = (x: unknown, integer = false): boolean =>
    x === null || (typeof x === "number" && Number.isFinite(x) && x >= 0 && (!integer || Number.isInteger(x)));
  if (v.status !== "success" && v.status !== "error") return false;
  if (v.exercise !== null && !["squats", "bicep_curls", "jumping_jacks"].includes(v.exercise as string)) return false;
  if (!numberOrNull(v.repetitions, true) || !numberOrNull(v.processed_frames, true) ||
      !numberOrNull(v.duration_seconds) || !numberOrNull(v.confidence) ||
      (typeof v.confidence === "number" && v.confidence > 1)) return false;
  if (typeof v.message !== "string" || !v.message.trim() || !Array.isArray(v.warnings) ||
      !v.warnings.every((w) => typeof w === "string" && w.trim().length > 0)) return false;
  return v.status === "success" ? v.exercise !== null :
    v.exercise === null && v.repetitions === null && v.confidence === null;
}

/** Rotas experimentais /api/v1/llm: feedback de execução por um LLM ("coach"). */
export type LlmProvider = "openai" | "compatible";
export type LlmLevel = "ok" | "attention" | "risk";
export interface LlmStatus {
  available: boolean;
  provider: LlmProvider | null;
  model: string | null;
  message: string;
}
export interface LlmFeedbackPoint {
  level: LlmLevel;
  title: string;
  detail: string;
}
export interface LlmFeedback {
  experimental: true;
  status: "success" | "error";
  /** Exercício e repetições vêm do motor (Random Forest e contador), não do LLM. */
  exercise: Exercise | null;
  repetitions: number | null;
  summary: string | null;
  points: LlmFeedbackPoint[];
  provider: LlmProvider | null;
  model: string | null;
  message: string;
}

const EXERCISES = ["squats", "bicep_curls", "jumping_jacks"];
const PROVIDERS = ["openai", "compatible"];
const LEVELS = ["ok", "attention", "risk"];
const stringOrNull = (x: unknown) => x === null || typeof x === "string";
const text = (x: unknown) => typeof x === "string" && x.trim().length > 0;

export function isLlmStatus(value: unknown): value is LlmStatus {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  return typeof v.available === "boolean" && (v.provider === null || PROVIDERS.includes(v.provider as string)) &&
    stringOrNull(v.model) && text(v.message);
}

export function isLlmFeedback(value: unknown): value is LlmFeedback {
  if (!value || typeof value !== "object") return false;
  const v = value as Record<string, unknown>;
  if (v.experimental !== true || (v.status !== "success" && v.status !== "error")) return false;
  if (v.exercise !== null && !EXERCISES.includes(v.exercise as string)) return false;
  if (v.repetitions !== null && !(Number.isInteger(v.repetitions) && (v.repetitions as number) >= 0)) return false;
  if (!stringOrNull(v.summary) || !stringOrNull(v.model) || !text(v.message) || !Array.isArray(v.points)) return false;
  if (v.provider !== null && !PROVIDERS.includes(v.provider as string)) return false;
  const pointsOk = v.points.every((p: unknown) => {
    if (!p || typeof p !== "object") return false;
    const x = p as Record<string, unknown>;
    return LEVELS.includes(x.level as string) && text(x.title) && text(x.detail);
  });
  if (!pointsOk) return false;
  return v.status === "success" ? text(v.summary) && v.points.length > 0 : v.summary === null && v.points.length === 0;
}

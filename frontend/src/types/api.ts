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

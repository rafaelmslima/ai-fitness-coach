import type { AnalysisMode } from "../types/api.ts";
import { ApiTransportError, createAnalysisClient } from "./api.ts";

const mode = import.meta.env.VITE_ANALYSIS_MODE ?? "real";
if (mode !== "real" && mode !== "demo") throw new ApiTransportError("VITE_ANALYSIS_MODE deve ser real ou demo.");
export const analysisClient = createAnalysisClient({
  baseUrl: import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? "http://127.0.0.1:8000/api/v1" : "/api/v1"),
  mode: mode as AnalysisMode,
});

import type { AnalysisResult } from "../types/api.ts";

export type DemoScenario = "success" | "error" | "low_quality";

export function demoAnalysis(scenario: DemoScenario = "success"): AnalysisResult {
  const result: AnalysisResult = {
    status: "success", exercise: "squats", repetitions: 5, confidence: null,
    duration_seconds: null, processed_frames: null,
    warnings: ["DEMONSTRAÇÃO: dados sintéticos fixos; nenhum vídeo foi analisado."],
    message: "DEMONSTRAÇÃO: exemplo de sucesso.",
  };
  if (scenario === "error") {
    Object.assign(result, { status: "error", exercise: null, repetitions: null,
      message: "[INVALID_VIDEO] DEMONSTRAÇÃO: exemplo de erro." });
  } else if (scenario === "low_quality") {
    Object.assign(result, { exercise: "jumping_jacks", repetitions: null,
      message: "DEMONSTRAÇÃO: contagem indisponível por baixa qualidade." });
    result.warnings.push("Enquadramento insuficiente no exemplo sintético.");
  }
  return result;
}

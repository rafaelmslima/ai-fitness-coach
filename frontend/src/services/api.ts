import { demoAnalysis, type DemoScenario } from "../mocks/analysis.ts";
import { isAnalysisResult, type AnalysisMode, type AnalysisOutcome } from "../types/api.ts";

export class ApiTransportError extends Error {}
export interface ApiConfig { baseUrl: string; mode: AnalysisMode; timeoutMs?: number }

/** Uma única fronteira HTTP. Nenhuma importação de dados/modelos científicos. */
export function createAnalysisClient(config: ApiConfig, http: typeof fetch = fetch) {
  // Servido pela própria API (uma porta só), o caminho é relativo: "/api/v1".
  const relative = /^\/(?!\/)[A-Za-z0-9_\-/]*$/.test(config.baseUrl);
  if (!relative) {
    const base = new URL(config.baseUrl);
    if (!["http:", "https:"].includes(base.protocol) || base.username || base.password || base.search || base.hash) {
      throw new ApiTransportError("URL pública da API inválida.");
    }
  }
  if (config.mode !== "real" && config.mode !== "demo") throw new ApiTransportError("Modo inválido.");
  const baseUrl = (relative ? config.baseUrl : new URL(config.baseUrl).href).replace(/\/$/, "");
  return {
    async analyze(file: File, scenario: DemoScenario = "success"): Promise<AnalysisOutcome> {
      if (config.mode === "demo") {
        return { result: demoAnalysis(scenario), mode: "demo", httpStatus: 200 };
      }
      const data = new FormData();
      data.append("file", file);
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), config.timeoutMs ?? 120_000);
      try {
        const response = await http(`${baseUrl}/analyze`, { method: "POST", body: data, signal: controller.signal });
        // O navegador define o boundary multipart; não preencher Content-Type manualmente.
        const result: unknown = await response.json();
        const mode = response.headers.get("X-Analysis-Mode");
        if (!isAnalysisResult(result) || (mode !== "real" && mode !== "demo") ||
            (!response.ok && result.status !== "error") || (response.ok && result.status !== "success")) {
          throw new ApiTransportError("Resposta incompatível com o contrato REST v1.");
        }
        return { result, mode, httpStatus: response.status };
      } catch (error) {
        if (error instanceof ApiTransportError) throw error;
        throw new ApiTransportError("API inacessível, resposta inválida ou prazo de espera excedido.");
      } finally {
        clearTimeout(timer);
      }
    },
  };
}

import { useEffect, useState } from "react";
import { Bot, CircleAlert, CircleCheck, LoaderCircle, Sparkles, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { analysisClient } from "@/services/config";
import type { LlmFeedback, LlmLevel, LlmStatus } from "@/types/api";

type Phase =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "done"; result: LlmFeedback }
  | { kind: "failed"; message: string };

export const LEVELS: Record<LlmLevel, { label: string; Icon: typeof CircleCheck }> = {
  ok: { label: "Bom", Icon: CircleCheck },
  attention: { label: "Dá para melhorar", Icon: CircleAlert },
  risk: { label: "Cuidado", Icon: TriangleAlert },
};

/** Remove o prefixo técnico [CODIGO] das mensagens do servidor. */
export function llmMessage(message: string): string {
  return message.replace(/^\[[A-Z0-9_]+\]\s*/, "");
}

/**
 * Feedback experimental de execução gerado por um LLM a partir dos ângulos medidos.
 * O exercício e as repetições continuam vindo do resultado oficial acima.
 */
export function LlmOpinion({ file }: { file: File }) {
  const [status, setStatus] = useState<LlmStatus | null>(null);
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });

  useEffect(() => {
    let alive = true;
    void analysisClient.llmStatus().then((value) => alive && setStatus(value));
    return () => { alive = false; };
  }, []);

  useEffect(() => setPhase({ kind: "idle" }), [file]);

  async function ask() {
    setPhase({ kind: "loading" });
    try {
      const { result } = await analysisClient.llmFeedback(file);
      setPhase(result.status === "success" ? { kind: "done", result } : { kind: "failed", message: llmMessage(result.message) });
    } catch {
      setPhase({ kind: "failed", message: "Não foi possível falar com o servidor. Tente de novo." });
    }
  }

  if (status === null) return null;

  return (
    <section className="llm" aria-labelledby="llm-title">
      <header className="llm__header">
        <Bot aria-hidden="true" />
        <div>
          <h2 id="llm-title">Como foi sua execução</h2>
          <p className="llm__badge">Experimental · feedback por IA, não substitui um profissional</p>
        </div>
      </header>

      {!status.available ? (
        <p className="llm__muted">{llmMessage(status.message)}</p>
      ) : (
        <>
          {phase.kind !== "done" && (
            <>
              <p className="llm__muted">
                A IA ({status.model}) recebe só os ângulos medidos dos seus movimentos, não o vídeo.
              </p>
              <div>
                <Button type="button" variant="secondary" disabled={phase.kind === "loading"} onClick={ask}>
                  {phase.kind === "loading" ? <LoaderCircle aria-hidden="true" className="animate-spin" />
                    : <Sparkles aria-hidden="true" />}
                  {phase.kind === "loading" ? "Avaliando a execução…" : phase.kind === "failed" ? "Tentar de novo" : "Avaliar minha execução"}
                </Button>
              </div>
            </>
          )}

          <div role="status" aria-live="polite">
            {phase.kind === "failed" && (
              <p className="llm__error"><CircleAlert aria-hidden="true" /> {phase.message}</p>
            )}
            {phase.kind === "done" && (
              <div className="llm__answer">
                <p className="llm__summary">{phase.result.summary}</p>
                <ul role="list" className="llm__points">
                  {phase.result.points.map((point, index) => {
                    const { label, Icon } = LEVELS[point.level];
                    return (
                      <li key={`${index}-${point.title}`} className="llm__point" data-level={point.level}>
                        <Icon aria-hidden="true" />
                        <div>
                          <p className="llm__point-title">
                            <span className="sr-only">{label}: </span>{point.title}
                          </p>
                          <p>{point.detail}</p>
                        </div>
                      </li>
                    );
                  })}
                </ul>
                <p className="llm__muted">
                  Ângulos estimados pela câmera em 2D: variam com a posição do celular. Se sentir dor, pare e procure um profissional.
                </p>
              </div>
            )}
          </div>
        </>
      )}
    </section>
  );
}

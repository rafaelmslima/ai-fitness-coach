import { LoaderCircle } from "lucide-react";
import { LEVELS } from "@/components/LlmOpinion";
import type { SetFeedback } from "@/hooks/liveView";

/** Avaliação experimental (LLM) sob uma série da tela ao vivo. Sem mensagem do servidor, não mostra nada. */
export function SetFeedbackView({ feedback }: { feedback: SetFeedback | undefined }) {
  if (!feedback) return null;
  return (
    <div className="set-feedback" role="status" aria-live="polite">
      {feedback.status === "pending" && (
        <p className="llm__muted set-feedback__pending">
          <LoaderCircle aria-hidden="true" className="animate-spin" /> Analisando execução…
        </p>
      )}
      {feedback.status === "error" && <p className="set-feedback__error">{feedback.message}</p>}
      {feedback.status === "success" && (
        <div className="llm__answer">
          <p className="llm__badge">Experimental · feedback por IA</p>
          <p className="llm__summary">{feedback.summary}</p>
          <ul role="list" className="llm__points">
            {feedback.points.map((point, index) => {
              const { label, Icon } = LEVELS[point.level] ?? LEVELS.attention;
              return (
                <li key={`${index}-${point.title}`} className="llm__point" data-level={point.level}>
                  <Icon aria-hidden="true" />
                  <div>
                    <p className="llm__point-title"><span className="sr-only">{label}: </span>{point.title}</p>
                    <p>{point.detail}</p>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}

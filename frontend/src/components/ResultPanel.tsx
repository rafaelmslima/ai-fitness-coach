import { useEffect, useRef } from "react";
import { motion, useReducedMotion } from "motion/react";
import { CircleAlert, Lightbulb, RotateCcw, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { POSES, PoseFigure } from "@/components/PoseFigure";
import type { ResultView } from "@/hooks/resultView";

interface ResultPanelProps {
  view: ResultView;
  onNewVideo: () => void;
  onRetry: () => void;
}

/** Painel do resultado. Recebe o foco ao aparecer para que leitores de tela o anunciem. */
export function ResultPanel({ view, onNewVideo, onRetry }: ResultPanelProps) {
  const heading = useRef<HTMLHeadingElement>(null);
  const reduced = useReducedMotion();
  // Única animação da tela: a chegada do resultado, em resposta ao pedido de análise.
  const reveal = reduced ? {} : {
    initial: { opacity: 0, y: 12 },
    animate: { opacity: 1, y: 0 },
    transition: { duration: 0.28, ease: [0.2, 0.7, 0.3, 1] as const },
  };

  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
    heading.current?.closest("section")?.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
  }, [view, reduced]);

  const demoBand = view.demo && (
    <p className="result__demo" role="note">
      <strong>Demonstração.</strong> Resultado de exemplo.
    </p>
  );

  if (view.kind === "error") {
    return (
      <motion.section className="result result--error" aria-labelledby="result-title" {...reveal}>
        {demoBand}
        <div className="result__error">
          <CircleAlert aria-hidden="true" className="result__error-icon" />
          <div>
            <h2 id="result-title" ref={heading} tabIndex={-1}>{view.title}</h2>
            <p>{view.hint}</p>
          </div>
        </div>
        <Tips items={view.tips} />
        <div className="result__actions">
          {view.retryable && (
            <Button type="button" onClick={onRetry}><RotateCcw aria-hidden="true" /> Tentar de novo</Button>
          )}
          <Button type="button" variant={view.retryable ? "secondary" : "default"} onClick={onNewVideo}>
            <Upload aria-hidden="true" /> Escolher outro vídeo
          </Button>
        </div>
      </motion.section>
    );
  }

  return (
    <motion.section className="result" aria-labelledby="result-title" {...reveal}>
      {demoBand}
      <div className="result__hero">
        <div className="result__exercise">
          <div className="result__glyph" aria-hidden="true">
            <PoseFigure pose={POSES[view.exercise]} />
          </div>
          <div>
            <h2 id="result-title" ref={heading} tabIndex={-1}>{view.exerciseName}</h2>
          </div>
        </div>
        <div className="result__count">
          {view.repetitions ? (
            <>
              <span className="result__count-value">{view.repetitions.value}</span>
              <span className="result__count-unit">{view.repetitions.unit}</span>
            </>
          ) : (
            <span className="result__count-missing">Não foi possível contar</span>
          )}
        </div>
      </div>

      <Tips items={view.tips} />

      <div className="result__actions">
        <Button type="button" onClick={onNewVideo}><Upload aria-hidden="true" /> Analisar outro vídeo</Button>
      </div>
    </motion.section>
  );
}

function Tips({ items }: { items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div className="result__tips">
      <h3>Para o próximo vídeo</h3>
      <ul role="list">
        {items.map((item, index) => (
          <li key={`${index}-${item}`}><Lightbulb aria-hidden="true" /><span>{item}</span></li>
        ))}
      </ul>
    </div>
  );
}

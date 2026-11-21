import { useEffect, useRef } from "react";
import { CircleAlert, RotateCcw, Upload } from "lucide-react";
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

  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
    heading.current?.closest("section")?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [view]);

  const demoBand = view.demo && (
    <p className="result__demo" role="note">
      <strong>Demonstração.</strong> Valores fixos de exemplo; o vídeo não foi analisado.
    </p>
  );

  if (view.kind === "error") {
    return (
      <section className="result result--error" aria-labelledby="result-title">
        {demoBand}
        <div className="result__error">
          <CircleAlert aria-hidden="true" className="result__error-icon" />
          <div>
            <h2 id="result-title" ref={heading} tabIndex={-1}>{view.title}</h2>
            <p className="result__error-text">{view.text}</p>
            <p>{view.hint}</p>
            {view.code && (
              <p className="result__code">
                Código <code>{view.code}</code> (HTTP {view.httpStatus})
              </p>
            )}
          </div>
        </div>
        <Warnings items={view.warnings} />
        <div className="result__actions">
          {view.retryable && (
            <Button type="button" onClick={onRetry}><RotateCcw aria-hidden="true" /> Tentar de novo</Button>
          )}
          <Button type="button" variant={view.retryable ? "secondary" : "default"} onClick={onNewVideo}>
            <Upload aria-hidden="true" /> Escolher outro vídeo
          </Button>
        </div>
      </section>
    );
  }

  return (
    <section className="result" aria-labelledby="result-title">
      {demoBand}
      <div className="result__hero">
        <div className="result__exercise">
          <div className="result__glyph" aria-hidden="true">
            <PoseFigure pose={POSES[view.exercise]} />
          </div>
          <div>
            <p className="result__kicker">Exercício identificado</p>
            <h2 id="result-title" ref={heading} tabIndex={-1}>{view.exerciseName}</h2>
          </div>
        </div>
        <div className="result__count" data-available={view.repetitions.available || undefined}>
          {view.repetitions.available ? (
            <>
              <span className="result__count-value">{view.repetitions.value}</span>
              <span className="result__count-unit">{view.repetitions.unit}</span>
            </>
          ) : (
            <>
              <span className="result__count-unit">Repetições</span>
              <span className="result__count-missing">{view.repetitions.value}</span>
              <span className="result__count-note">Veja os avisos abaixo.</span>
            </>
          )}
        </div>
      </div>

      <dl className="result__metrics">
        {view.metrics.map((metric) => (
          <div key={metric.id} data-available={metric.available || undefined}>
            <dt>{metric.label}</dt>
            <dd className="result__metric-value">{metric.value}</dd>
            {metric.fraction !== undefined && (
              <dd className="result__meter" aria-hidden="true">
                <span style={{ inlineSize: `${metric.fraction * 100}%` }} />
              </dd>
            )}
            <dd className="result__metric-note">{metric.note}</dd>
          </div>
        ))}
      </dl>

      <Warnings items={view.warnings} />
      <p className="result__message">{view.message}</p>

      <div className="result__actions">
        <Button type="button" onClick={onNewVideo}><Upload aria-hidden="true" /> Analisar outro vídeo</Button>
      </div>
    </section>
  );
}

function Warnings({ items }: { items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div className="result__warnings">
      <h3>{items.length === 1 ? "Aviso" : "Avisos"}</h3>
      <ul>
        {items.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}
      </ul>
    </div>
  );
}

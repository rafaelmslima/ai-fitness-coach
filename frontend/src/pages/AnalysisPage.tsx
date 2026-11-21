import { useEffect, useReducer, useRef, useState } from "react";
import { CircleAlert, Film, LoaderCircle, Play, RotateCcw, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { VideoDropzone } from "@/components/VideoDropzone";
import {
  analysisReducer, canAnalyze, createPreviewUrls, describeApiError, formatBytes, formatSeconds,
  initialAnalysisState, MAX_VIDEO_SECONDS,
} from "@/hooks/analysisState";
import type { DemoScenario } from "@/mocks/analysis";
import { ApiTransportError } from "@/services/api";
import { analysisClient } from "@/services/config";
import type { AnalysisOutcome, Exercise } from "@/types/api";

const isDemo = import.meta.env.VITE_ANALYSIS_MODE === "demo";

const EXERCISE_NAMES: Record<Exercise, string> = {
  squats: "Agachamento",
  bicep_curls: "Rosca bíceps",
  jumping_jacks: "Polichinelo",
};

const SCENARIOS: { id: DemoScenario; label: string }[] = [
  { id: "success", label: "Sucesso" },
  { id: "low_quality", label: "Baixa qualidade" },
  { id: "error", label: "Vídeo inválido" },
];

export function AnalysisPage() {
  const [state, dispatch] = useReducer(analysisReducer, initialAnalysisState);
  const [scenario, setScenario] = useState<DemoScenario>("success");
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewFailed, setPreviewFailed] = useState(false);
  const previews = useRef(createPreviewUrls());
  const busy = useRef(false);

  const file = "file" in state ? state.file : null;
  const selectionId = "id" in state ? state.id : 0;
  const duration = "duration" in state ? state.duration : null;
  const processing = state.phase === "processing";

  // Uma URL de objeto por arquivo; revogada ao trocar, remover ou sair da tela.
  useEffect(() => {
    setPreviewFailed(false);
    setPreviewUrl(previews.current.show(file));
    return () => {
      previews.current.show(null);
    };
  }, [file]);

  async function analyze() {
    if (busy.current || !canAnalyze(state)) return;
    busy.current = true;
    const { id, file: video } = state;
    dispatch({ type: "start", id });
    try {
      const outcome = await analysisClient.analyze(video, scenario);
      dispatch({ type: "succeed", id, outcome });
    } catch (error) {
      const message = error instanceof ApiTransportError
        ? `${error.message} Confira se a API está rodando e tente de novo.`
        : "A análise falhou por um erro inesperado. Tente de novo.";
      dispatch({ type: "fail", id, error: message });
    } finally {
      busy.current = false;
    }
  }

  const durationError = state.phase === "ready" ? state.error : null;

  return (
    <div className="analysis">
      <header className="analysis__intro">
        <h1>Análise de vídeo</h1>
        <p>
          Envie um MP4 de até {MAX_VIDEO_SECONDS} segundos, com uma pessoa e o corpo inteiro
          no quadro, fazendo um único exercício.
        </p>
      </header>

      {isDemo && (
        <p className="demo-banner" role="note">
          <strong>Demonstração.</strong> Os resultados são fixos e o vídeo não é analisado.
        </p>
      )}

      <div className="analysis__grid">
        <div className="viewfinder analysis__stage">
          {file && previewUrl ? (
            <>
              <video
                key={previewUrl}
                className="analysis__video"
                src={previewUrl}
                controls
                muted
                playsInline
                preload="metadata"
                aria-label={`Prévia de ${file.name}`}
                onLoadedMetadata={(event) =>
                  dispatch({ type: "duration", id: selectionId, seconds: event.currentTarget.duration })}
                onError={() => setPreviewFailed(true)}
              />
              {previewFailed && (
                <p className="analysis__stage-note">
                  Este navegador não consegue exibir a prévia. Você ainda pode enviar o vídeo.
                </p>
              )}
            </>
          ) : (
            <VideoDropzone
              disabled={processing}
              onFile={(selected) => dispatch({ type: "select", file: selected })}
              onReject={(error) => dispatch({ type: "reject", error })}
            />
          )}
        </div>

        <aside className="analysis__panel" aria-label="Envio">
          {state.phase === "empty" && (
            <p className="panel-empty">Nenhum vídeo escolhido. Arraste um arquivo ou use o botão da área ao lado.</p>
          )}

          {state.phase === "rejected" && (
            <div className="notice notice--error" role="alert">
              <CircleAlert aria-hidden="true" />
              <div>
                <p className="notice__title">{state.name ? `${state.name} não pode ser usado` : "Arquivo não aceito"}</p>
                <p>{state.error}</p>
              </div>
            </div>
          )}

          {file && (
            <div className="file-card">
              <Film aria-hidden="true" className="file-card__icon" />
              <dl>
                <dt className="sr-only">Arquivo</dt>
                <dd className="file-card__name">{file.name}</dd>
                <dt className="sr-only">Tamanho e duração</dt>
                <dd className="file-card__meta">
                  <span>{formatBytes(file.size)}</span>
                  {duration !== null && <span>{formatSeconds(duration)}</span>}
                </dd>
              </dl>
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                aria-label="Remover vídeo"
                disabled={processing}
                onClick={() => dispatch({ type: "clear" })}
              >
                <X aria-hidden="true" />
              </Button>
            </div>
          )}

          {durationError && (
            <div className="notice notice--error" role="alert">
              <CircleAlert aria-hidden="true" />
              <div>
                <p className="notice__title">Vídeo longo demais</p>
                <p>{durationError}</p>
              </div>
            </div>
          )}

          {isDemo && file && (
            <fieldset className="scenario" disabled={processing}>
              <legend>Cenário da demonstração</legend>
              <div className="scenario__options">
                {SCENARIOS.map(({ id, label }) => (
                  <label key={id}>
                    <input
                      type="radio"
                      name="scenario"
                      value={id}
                      checked={scenario === id}
                      onChange={() => {
                        setScenario(id);
                        dispatch({ type: "reset" });
                      }}
                    />
                    {label}
                  </label>
                ))}
              </div>
            </fieldset>
          )}

          {(state.phase === "ready" || state.phase === "processing" || state.phase === "failed") && (
            <Button
              type="button"
              size="lg"
              className="analysis__submit"
              disabled={!canAnalyze(state)}
              onClick={analyze}
            >
              {processing ? <LoaderCircle aria-hidden="true" className="animate-spin" />
                : state.phase === "failed" ? <RotateCcw aria-hidden="true" /> : <Play aria-hidden="true" />}
              {processing ? "Analisando…" : state.phase === "failed" ? "Tentar de novo" : "Analisar vídeo"}
            </Button>
          )}

          <div role="status" aria-live="polite" className="analysis__live">
            {processing && (
              <p className="panel-progress">
                Analisando o vídeo. Isso pode levar até 2 minutos; mantenha esta página aberta.
              </p>
            )}
          </div>

          {state.phase === "failed" && (
            <div className="notice notice--error" role="alert">
              <CircleAlert aria-hidden="true" />
              <div>
                <p className="notice__title">Não foi possível falar com a API</p>
                <p>{state.error}</p>
              </div>
            </div>
          )}

          {state.phase === "done" && (
            <>
              <OutcomeSummary outcome={state.outcome} />
              <Button type="button" variant="secondary" onClick={() => dispatch({ type: "clear" })}>
                Analisar outro vídeo
              </Button>
            </>
          )}
        </aside>
      </div>
    </div>
  );
}

/** Resumo enxuto da resposta; o painel completo de resultados vem na etapa seguinte. */
function OutcomeSummary({ outcome }: { outcome: AnalysisOutcome }) {
  const { result, mode } = outcome;
  const demoTag = mode === "demo" && <span className="outcome__demo">Demonstração</span>;

  if (result.status === "error") {
    const error = describeApiError(result.message);
    return (
      <section className="outcome outcome--error" aria-labelledby="outcome-title" role="alert">
        {demoTag}
        <h2 id="outcome-title">{error.title}</h2>
        <p>{error.text}</p>
        <p className="outcome__hint">{error.hint}</p>
        {error.code && <code className="outcome__code">{error.code}</code>}
      </section>
    );
  }

  return (
    <section className="outcome" aria-labelledby="outcome-title">
      {demoTag}
      <p className="outcome__label">Exercício identificado</p>
      <h2 id="outcome-title">{result.exercise ? EXERCISE_NAMES[result.exercise] : "Indisponível"}</h2>
      {result.repetitions === null ? (
        <p className="outcome__reps outcome__reps--missing">Contagem de repetições indisponível</p>
      ) : (
        <p className="outcome__reps">
          <span className="outcome__reps-value">{result.repetitions}</span>
          <span> {result.repetitions === 1 ? "repetição" : "repetições"}</span>
        </p>
      )}
      {result.warnings.length > 0 && (
        <ul className="outcome__warnings" aria-label="Avisos">
          {result.warnings.map((warning) => <li key={warning}>{warning}</li>)}
        </ul>
      )}
      <p className="outcome__message">{result.message}</p>
    </section>
  );
}

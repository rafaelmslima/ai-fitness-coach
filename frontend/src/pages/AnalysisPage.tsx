import { useEffect, useMemo, useReducer, useRef, useState } from "react";
import { CircleAlert, CirclePause, Film, LoaderCircle, Play, RotateCcw, ScanLine, Sun, UserRound, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { LlmOpinion } from "@/components/LlmOpinion";
import { ResultPanel } from "@/components/ResultPanel";
import { VideoDropzone } from "@/components/VideoDropzone";
import {
  analysisReducer, canAnalyze, createPreviewUrls, estimateAnalysisSeconds, formatBytes, formatSeconds,
  initialAnalysisState,
} from "@/hooks/analysisState";
import { buildResultView } from "@/hooks/resultView";
import type { DemoScenario } from "@/mocks/analysis";
import { analysisClient } from "@/services/config";

const isDemo = import.meta.env.VITE_ANALYSIS_MODE === "demo";

const SCENARIOS: { id: DemoScenario; label: string }[] = [
  { id: "success", label: "Sucesso" },
  { id: "low_quality", label: "Baixa qualidade" },
  { id: "error", label: "Vídeo inválido" },
];

const recordingTips = [
  { icon: ScanLine, text: "Mostre o corpo inteiro, de frente ou de lado. Na rosca, prefira gravar de lado." },
  { icon: CirclePause, text: "Comece e termine parado na posição inicial." },
  { icon: UserRound, text: "Grave uma pessoa e um exercício por vídeo, de 5 a 20 segundos." },
  { icon: Sun, text: "Use boa luz e apoie o celular para ele ficar parado." },
];

export function AnalysisPage() {
  const [state, dispatch] = useReducer(analysisReducer, initialAnalysisState);
  const [scenario, setScenario] = useState<DemoScenario>("success");
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewFailed, setPreviewFailed] = useState(false);
  const previews = useRef(createPreviewUrls());
  const busy = useRef(false);
  const retryPending = useRef(false);
  // Ao remover o vídeo, o botão clicado some; o foco vai para o campo de arquivo.
  const [focusPicker, setFocusPicker] = useState(false);
  const clearSelection = () => {
    setFocusPicker(true);
    dispatch({ type: "clear" });
  };

  const file = "file" in state ? state.file : null;
  const selectionId = "id" in state ? state.id : 0;
  const duration = "duration" in state ? state.duration : null;
  const processing = state.phase === "processing";
  const estimatedSeconds = estimateAnalysisSeconds(duration);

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
    } catch {
      dispatch({
        type: "fail", id,
        error: "Tente de novo. Se o problema continuar, recarregue a página.",
      });
    } finally {
      busy.current = false;
    }
  }

  // "Tentar de novo" volta ao estado pronto e dispara a análise após a atualização.
  useEffect(() => {
    if (retryPending.current && state.phase === "ready") {
      retryPending.current = false;
      void analyze();
    }
  });

  const durationError = state.phase === "ready" ? state.error : null;
  const outcome = state.phase === "done" ? state.outcome : null;
  const resultView = useMemo(() => (outcome ? buildResultView(outcome, file?.name) : null), [outcome, file?.name]);
  const showDemoBanner = isDemo || outcome?.mode === "demo";

  return (
    <div className="analysis">
      <header className="analysis__intro">
        <h1>Análise de vídeo</h1>
      </header>

      {showDemoBanner && (
        <p className="demo-banner" role="note">
          <strong>Demonstração.</strong> Os resultados são fixos e o vídeo não é analisado.
        </p>
      )}

      {!file && (
        <section className="recording-guide" aria-labelledby="recording-guide-title">
          <h2 id="recording-guide-title">Como gravar</h2>
          <ul role="list">
            {recordingTips.map(({ icon: Icon, text }) => (
              <li key={text}><Icon aria-hidden="true" /><span>{text}</span></li>
            ))}
          </ul>
        </section>
      )}

      <div className="analysis__grid" data-empty={state.phase === "empty" || undefined}>
        <div className="viewfinder analysis__stage" data-preview-failed={previewFailed || undefined}>
          {file && previewUrl ? (
            <>
              {!previewFailed && (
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
              )}
              {previewFailed && (
                <p className="analysis__stage-note" role="status">
                  A prévia não está disponível neste navegador. Você ainda pode analisar o vídeo.
                </p>
              )}
            </>
          ) : (
            <VideoDropzone
              disabled={processing}
              autoFocus={focusPicker}
              onFile={(selected) => {
                setFocusPicker(false);
                dispatch({ type: "select", file: selected });
              }}
              onReject={(error) => dispatch({ type: "reject", error })}
            />
          )}
        </div>

        <aside className="analysis__panel" aria-label="Envio">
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
                onClick={clearSelection}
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
                <strong>Analisando seus movimentos…</strong>
                {estimatedSeconds === null
                  ? "A análise costuma levar de 10 a 60 segundos."
                  : `A análise costuma levar cerca de ${estimatedSeconds} segundos com um vídeo desse tamanho.`}
              </p>
            )}
            {resultView && (
              <p className="sr-only">
                {resultView.kind === "success" ? "Análise concluída." : "A análise não foi concluída."}
              </p>
            )}
          </div>

          {state.phase === "failed" && (
            <div className="notice notice--error" role="alert">
              <CircleAlert aria-hidden="true" />
              <div>
                <p className="notice__title">Não conseguimos concluir a análise</p>
                <p>{state.error}</p>
              </div>
            </div>
          )}

        </aside>
      </div>

      {resultView && (
        <ResultPanel
          view={resultView}
          onNewVideo={clearSelection}
          onRetry={() => {
            retryPending.current = true;
            dispatch({ type: "reset" });
          }}
        />
      )}

      {resultView && file && !showDemoBanner && <LlmOpinion file={file} />}
    </div>
  );
}

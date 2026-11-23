import { useState } from "react";
import { ArrowRight, CircleAlert, CircleHelp } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";

const colors = [
  { label: "Fundo", token: "background", hex: "#0B0F14" },
  { label: "Superfície", token: "surface", hex: "#151B23" },
  { label: "Destaque", token: "accent", hex: "#BEF264" },
  { label: "Texto", token: "text", hex: "#F8FAFC" },
  { label: "Texto secundário", token: "muted", hex: "#94A3B8" },
];

export function ComponentsPage() {
  const [loading, setLoading] = useState(false);

  return (
    <TooltipProvider>
      <div className="component-catalog">
        <div>
          <h1>Componentes</h1>
          <p>Catálogo de interface do AI Fitness Coach.</p>
        </div>

        <section className="catalog-section" aria-labelledby="catalog-theme">
          <h2 id="catalog-theme">Paleta</h2>
          <ul className="catalog-colors">
            {colors.map(({ label, token, hex }) => (
              <li key={token}>
                <span className="catalog-swatch" style={{ backgroundColor: `var(--${token})` }} />
                <span>{label}</span>
                <code>{hex}</code>
              </li>
            ))}
          </ul>
        </section>

        <section className="catalog-section" aria-labelledby="catalog-controls">
          <h2 id="catalog-controls">Botões e dicas</h2>
          <div className="catalog-controls">
            <Button asChild>
              <a href="#/analise">Ir para análise <ArrowRight aria-hidden="true" /></a>
            </Button>
            <Button variant="secondary" disabled>Indisponível</Button>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button type="button" variant="outline" size="icon" aria-label="Formatos aceitos">
                  <CircleHelp aria-hidden="true" />
                </Button>
              </TooltipTrigger>
              <TooltipContent sideOffset={6}>Envie um arquivo MP4.</TooltipContent>
            </Tooltip>
          </div>
        </section>

        <section className="catalog-section" aria-labelledby="catalog-status">
          <h2 id="catalog-status">Estados</h2>
          <div className="catalog-controls">
            <Badge variant="outline">Demonstração</Badge>
            <Badge variant="secondary">Indisponível</Badge>
          </div>
          <Alert variant="destructive" role="note">
            <CircleAlert aria-hidden="true" />
            <AlertTitle>Formato incompatível</AlertTitle>
            <AlertDescription>Selecione um arquivo MP4 e tente novamente.</AlertDescription>
          </Alert>
          <Card>
            <CardHeader>
              <CardTitle><h3>Carregamento</h3></CardTitle>
              <CardDescription>Prévia do estado enquanto o resultado é preparado.</CardDescription>
            </CardHeader>
            <CardContent className="catalog-controls">
              <Button type="button" variant="secondary" aria-pressed={loading} onClick={() => setLoading((visible) => !visible)}>
                Simular carregamento
              </Button>
              <div className="catalog-loading" role="status">
                {loading && (
                  <>
                    <span className="sr-only">Carregando resultado.</span>
                    <Skeleton className="h-4 w-36 max-w-full" aria-hidden="true" />
                  </>
                )}
              </div>
            </CardContent>
          </Card>
        </section>
      </div>
    </TooltipProvider>
  );
}

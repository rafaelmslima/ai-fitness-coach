import { Button } from "@/components/ui/button";

export function HomePage() {
  return (
    <>
      <h1>AI Fitness Coach</h1>
      <p>Projeto acadêmico de identificação de exercícios e contagem de repetições em vídeo.</p>
      <Button asChild className="mt-5">
        <a href="#/analise">Ir para análise</a>
      </Button>
    </>
  );
}

import { ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { POSES, PoseFigure, SquatLoop } from "@/components/PoseFigure";

const exercises = [
  { id: "squats", name: "Agachamento", movement: "Descer flexionando joelhos e quadril e voltar a ficar de pé." },
  { id: "bicep_curls", name: "Rosca bíceps", movement: "Flexionar os cotovelos levando as mãos aos ombros e estender." },
  { id: "jumping_jacks", name: "Polichinelo", movement: "Abrir braços e pernas num salto e fechar de novo." },
] as const;

const steps = [
  { title: "Grave", text: "Faça um vídeo de 5 a 20 segundos, com o corpo inteiro no quadro e boa luz." },
  { title: "Envie", text: "Escolha um vídeo da sua galeria e aguarde a análise." },
  { title: "Veja o resultado", text: "Confira o exercício, as repetições e as dicas para a próxima gravação." },
];

export function HomePage() {
  return (
    <div className="home">
      <section className="home-hero" aria-labelledby="home-title">
        <div className="home-hero__copy">
          <h1 id="home-title">Grave o treino. O app conta as repetições.</h1>
          <p className="home-lede">
            Envie um vídeo curto de agachamento, rosca bíceps ou polichinelo. Veja qual exercício
            foi reconhecido e quantas repetições conseguimos contar.
          </p>
          <Button asChild size="lg" className="home-cta">
            <a href="#/analise">Analisar um vídeo <ArrowRight aria-hidden="true" /></a>
          </Button>
        </div>
        <figure className="viewfinder">
          <SquatLoop />
          <figcaption>Agachamento ilustrado.</figcaption>
        </figure>
      </section>

      <section className="home-exercises" aria-labelledby="home-exercises">
        <h2 id="home-exercises">Três exercícios reconhecidos</h2>
        <ul role="list">
          {exercises.map(({ id, name, movement }) => (
            <li key={id}>
              <PoseFigure pose={POSES[id]} joints={false} className="exercise-glyph" />
              <h3>{name}</h3>
              <p>{movement}</p>
            </li>
          ))}
        </ul>
      </section>

      <section className="home-steps" aria-labelledby="home-steps">
        <h2 id="home-steps">Como funciona</h2>
        <ol role="list">
          {steps.map(({ title, text }) => (
            <li key={title}>
              <h3>{title}</h3>
              <p>{text}</p>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}

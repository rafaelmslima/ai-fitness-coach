import { ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { POSES, PoseFigure, SquatLoop } from "@/components/PoseFigure";

const exercises = [
  { id: "squats", name: "Agachamento", movement: "Descer flexionando joelhos e quadril e voltar a ficar de pé." },
  { id: "bicep_curls", name: "Rosca bíceps", movement: "Flexionar os cotovelos levando as mãos aos ombros e estender." },
  { id: "jumping_jacks", name: "Polichinelo", movement: "Abrir braços e pernas num salto e fechar de novo." },
] as const;

const steps = [
  { title: "Grave", text: "Um MP4 de 5 a 20 segundos, a partir de 15 FPS, com uma pessoa e o corpo inteiro no quadro." },
  { title: "Envie", text: "O vídeo vai para a API do projeto, que localiza os pontos do corpo em cada quadro." },
  { title: "Leia o resultado", text: "Exercício, repetições e avisos. O que não puder ser medido aparece como indisponível." },
];

export function HomePage() {
  return (
    <div className="home">
      <section className="home-hero" aria-labelledby="home-title">
        <div className="home-hero__copy">
          <h1 id="home-title">Grave o treino. O app conta as repetições.</h1>
          <p className="home-lede">
            Envie um vídeo curto de agachamento, rosca bíceps ou polichinelo. O modelo
            identifica o exercício pela posição do corpo e conta cada repetição completa.
          </p>
          <Button asChild size="lg" className="home-cta">
            <a href="#/analise">Analisar um vídeo <ArrowRight aria-hidden="true" /></a>
          </Button>
        </div>
        <figure className="viewfinder">
          <SquatLoop />
          <figcaption>Ilustração do rastreamento de pose durante um agachamento.</figcaption>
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

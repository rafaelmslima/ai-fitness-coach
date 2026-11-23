import { useEffect, useRef, useState } from "react";
import { Pause, Play } from "lucide-react";
import { useReducedMotion } from "motion/react";

/** Ilustrações de pose em estilo de landmarks. Não representam medidas do modelo. */

type Joint =
  | "head" | "neck" | "shL" | "shR" | "elL" | "elR" | "wrL" | "wrR"
  | "hipL" | "hipR" | "knL" | "knR" | "anL" | "anR";
type Point = readonly [number, number];
export type Pose = Record<Joint, Point>;

const BONES: [Joint, Joint][] = [
  ["head", "neck"], ["neck", "shL"], ["neck", "shR"], ["shL", "shR"],
  ["shL", "elL"], ["elL", "wrL"], ["shR", "elR"], ["elR", "wrR"],
  ["shL", "hipL"], ["shR", "hipR"], ["hipL", "hipR"],
  ["hipL", "knL"], ["knL", "anL"], ["hipR", "knR"], ["knR", "anR"],
];

const standing: Pose = {
  head: [100, 34], neck: [100, 58], shL: [80, 66], shR: [120, 66],
  elL: [73, 102], elR: [127, 102], wrL: [71, 136], wrR: [129, 136],
  hipL: [88, 138], hipR: [112, 138], knL: [86, 188], knR: [114, 188],
  anL: [86, 238], anR: [114, 238],
};

const squatting: Pose = {
  head: [100, 80], neck: [100, 103], shL: [80, 111], shR: [120, 111],
  elL: [76, 138], elR: [124, 138], wrL: [94, 128], wrR: [106, 128],
  hipL: [86, 176], hipR: [114, 176], knL: [68, 200], knR: [132, 200],
  anL: [82, 238], anR: [118, 238],
};

export const POSES = {
  squats: squatting,
  bicep_curls: {
    ...standing,
    elL: [76, 104], elR: [124, 104], wrL: [82, 74], wrR: [118, 74],
  },
  jumping_jacks: {
    ...standing,
    elL: [62, 42], elR: [138, 42], wrL: [56, 10], wrR: [144, 10],
    knL: [74, 188], knR: [126, 188], anL: [62, 238], anR: [138, 238],
  },
} satisfies Record<string, Pose>;

function mix(a: Pose, b: Pose, t: number): Pose {
  const out = {} as Record<Joint, Point>;
  for (const joint of Object.keys(a) as Joint[]) {
    out[joint] = [a[joint][0] + (b[joint][0] - a[joint][0]) * t, a[joint][1] + (b[joint][1] - a[joint][1]) * t];
  }
  return out;
}

interface PoseFigureProps {
  pose: Pose;
  className?: string;
  /** Mostra os pontos articulares; glifos pequenos ficam mais limpos sem eles. */
  joints?: boolean;
}

export function PoseFigure({ pose, className, joints = true }: PoseFigureProps) {
  return (
    <svg className={className} viewBox="0 0 200 250" aria-hidden="true" focusable="false">
      <g className="pose-bones">
        {BONES.map(([a, b]) => (
          <line key={`${a}-${b}`} x1={pose[a][0]} y1={pose[a][1]} x2={pose[b][0]} y2={pose[b][1]} />
        ))}
      </g>
      <circle className="pose-head" cx={pose.head[0]} cy={pose.head[1] - 6} r={13} />
      {joints && (
        <g className="pose-joints">
          {(Object.keys(pose) as Joint[]).filter((j) => j !== "head").map((joint) => (
            <circle key={joint} cx={pose[joint][0]} cy={pose[joint][1]} r={4} />
          ))}
        </g>
      )}
    </svg>
  );
}

const PERIOD_MS = 2400;
const TICKS = 5;

/** Agachamento em loop com marcas de repetição. Pode ser pausado (WCAG 2.2.2) e fica
 *  estático com movimento reduzido. */
export function SquatLoop() {
  const reduced = useReducedMotion();
  const [paused, setPaused] = useState(false);
  const [frame, setFrame] = useState({ t: 0.5, reps: 3 });
  const elapsed = useRef(0);

  useEffect(() => {
    if (reduced || paused) return;
    let raf = 0;
    let last = performance.now();
    const tick = (now: number) => {
      elapsed.current += now - last;
      last = now;
      const phase = (elapsed.current % PERIOD_MS) / PERIOD_MS;
      const cycles = Math.floor(elapsed.current / PERIOD_MS);
      setFrame({ t: (1 - Math.cos(phase * Math.PI * 2)) / 2, reps: cycles % (TICKS + 1) });
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [reduced, paused]);

  const t = reduced ? 0.5 : frame.t;
  const reps = reduced ? 3 : frame.reps;

  return (
    <div className="squat-loop">
      <PoseFigure pose={mix(standing, squatting, t)} className="squat-loop__figure" />
      <div className="squat-loop__ticks" aria-hidden="true">
        {Array.from({ length: TICKS }, (_, i) => (
          <span key={i} data-done={i < reps || undefined} />
        ))}
      </div>
      {!reduced && (
        <button
          type="button"
          className="squat-loop__toggle"
          onClick={() => setPaused((value) => !value)}
        >
          {paused ? <Play aria-hidden="true" /> : <Pause aria-hidden="true" />}
          {paused ? "Continuar animação" : "Pausar animação"}
        </button>
      )}
    </div>
  );
}

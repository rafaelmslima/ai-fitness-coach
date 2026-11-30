import { useEffect, useRef, type RefObject } from "react";

/** Conexões do esqueleto de 33 pontos. Só desenho: nada é medido ou calculado aqui. */
const BONES: [number, number][] = [
  [11, 12], [11, 13], [13, 15], [12, 14], [14, 16],
  [11, 23], [12, 24], [23, 24],
  [23, 25], [25, 27], [24, 26], [26, 28],
  [27, 29], [29, 31], [28, 30], [30, 32],
  [0, 11], [0, 12],
];
const MIN_VISIBILITY = 0.4;
/** Sem notícia do servidor por tanto tempo, o desenho some em vez de ficar congelado. */
const STALE_MS = 1000;

export interface PoseSnapshot {
  landmarks: [number, number, number][] | null;
  receivedAt: number;
}

interface PoseOverlayProps {
  poseRef: RefObject<PoseSnapshot | null>;
  className?: string;
}

export function PoseOverlay({ poseRef, className }: PoseOverlayProps) {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const element = canvas.current;
    const context = element?.getContext("2d");
    if (!element || !context) return;
    let frame = 0;

    const draw = () => {
      frame = requestAnimationFrame(draw);
      const box = element.getBoundingClientRect();
      const ratio = window.devicePixelRatio || 1;
      const width = Math.max(1, Math.round(box.width * ratio));
      const height = Math.max(1, Math.round(box.height * ratio));
      if (element.width !== width || element.height !== height) {
        element.width = width;
        element.height = height;
      }
      context.clearRect(0, 0, width, height);
      const pose = poseRef.current;
      if (!pose?.landmarks || performance.now() - pose.receivedAt > STALE_MS) return;

      const point = (index: number) => {
        const p = pose.landmarks![index];
        return p && p[2] >= MIN_VISIBILITY ? { x: p[0] * width, y: p[1] * height } : null;
      };
      const accent = getComputedStyle(element).getPropertyValue("--accent").trim() || "#bef264";
      context.lineCap = "round";
      context.lineWidth = Math.max(2, 3 * ratio);
      context.strokeStyle = accent;
      context.beginPath();
      for (const [a, b] of BONES) {
        const from = point(a);
        const to = point(b);
        if (!from || !to) continue;
        context.moveTo(from.x, from.y);
        context.lineTo(to.x, to.y);
      }
      context.stroke();
      context.fillStyle = "#ffffff";
      context.strokeStyle = accent;
      context.lineWidth = Math.max(1.5, 2 * ratio);
      for (let i = 11; i <= 32; i += 1) {
        const p = point(i);
        if (!p) continue;
        context.beginPath();
        context.arc(p.x, p.y, Math.max(3, 4 * ratio), 0, Math.PI * 2);
        context.fill();
        context.stroke();
      }
    };
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  }, [poseRef]);

  return <canvas ref={canvas} className={className} aria-hidden="true" />;
}

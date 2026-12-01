/**
 * Decorative contour lines for the sign-in page: rings with a deterministic wobble, not a real
 * map and not data. aria-hidden, coloured with tokens through classes.
 */
const CENTRES = [
  { x: 160, y: 210, rings: 9, seed: 1.3 },
  { x: 470, y: 520, rings: 11, seed: 2.1 },
  { x: 520, y: 120, rings: 5, seed: 3.7 },
];

function ring(cx: number, cy: number, radius: number, seed: number): string {
  const points: string[] = [];
  for (let i = 0; i <= 72; i++) {
    const a = (i / 72) * Math.PI * 2;
    const wobble = 1 + 0.12 * Math.sin(3 * a + seed) + 0.06 * Math.cos(5 * a + seed * 0.7);
    const x = cx + Math.cos(a) * radius * wobble;
    const y = cy + Math.sin(a) * radius * wobble * 0.82;
    points.push(`${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`);
  }
  return `${points.join("")}Z`;
}

const PATHS = CENTRES.flatMap((c) =>
  Array.from({ length: c.rings }, (_, r) => ring(c.x, c.y, (r + 1) * 34, c.seed * (r + 1) * 0.4)),
);

export function ContourArt() {
  return (
    <svg
      aria-hidden
      viewBox="0 0 640 720"
      preserveAspectRatio="xMidYMid slice"
      className="absolute inset-0 h-full w-full"
    >
      {PATHS.map((d, i) => (
        <path
          key={i}
          d={d}
          fill="none"
          strokeWidth={i % 4 === 0 ? 1.4 : 0.8}
          className={i % 4 === 0 ? "stroke-contour-strong" : "stroke-contour"}
          opacity={0.7}
        />
      ))}
    </svg>
  );
}

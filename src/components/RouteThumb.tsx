import type { LineString } from "../api";

type Props = {
  geometry?: LineString | null;
  className?: string;
  accent?: "green" | "blue" | "terra" | "sand";
  stops?: { lat: number; lng: number }[];
};

const ACCENTS: Record<string, string> = {
  green: "#3B4A3F",
  blue: "#4F7DD9",
  terra: "#C8543A",
  sand: "#B8924A",
};

/** A lightweight, real preview of the route drawn from its GeoJSON. */
export function RouteThumb({ geometry, className = "", accent = "terra", stops = [] }: Props) {
  const coords = geometry?.coordinates ?? [];
  const points = stops.length > 0 ? stops.map((stop) => [stop.lng, stop.lat] as [number, number]) : coords;

  let path = "";
  let start: [number, number] | null = null;
  let end: [number, number] | null = null;
  let dots: [number, number][] = [];

  if (points.length >= 2) {
    const lngs = points.map((p) => p[0]);
    const lats = points.map((p) => p[1]);
    const minLng = Math.min(...lngs);
    const maxLng = Math.max(...lngs);
    const minLat = Math.min(...lats);
    const maxLat = Math.max(...lats);
    const spanLng = maxLng - minLng || 0.001;
    const spanLat = maxLat - minLat || 0.001;
    const pad = 26;
    const width = 320 - pad * 2;
    const height = 150 - pad * 2;
    const scale = Math.min(width / spanLng, height / spanLat);
    const offsetX = pad + (width - spanLng * scale) / 2;
    const offsetY = pad + (height - spanLat * scale) / 2;
    const project = (lng: number, lat: number): [number, number] => [
      offsetX + (lng - minLng) * scale,
      150 - (offsetY + (lat - minLat) * scale),
    ];
    const projected = points.map(([lng, lat]) => project(lng, lat));
    path = projected.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
    start = projected[0];
    end = projected[projected.length - 1];
    dots = projected.slice(1, -1).filter((_, index) => index % Math.ceil(projected.length / 6) === 0);
  }

  const stroke = ACCENTS[accent] ?? ACCENTS.terra;

  return (
    <div className={`route-thumb route-thumb--${accent} ${className}`.trim()}>
      <svg viewBox="0 0 320 150" preserveAspectRatio="xMidYMid slice" role="img" aria-label="Схема маршрута">
        <defs>
          <pattern id={`grid-${accent}`} width="26" height="26" patternUnits="userSpaceOnUse">
            <path d="M26 0H0v26" fill="none" stroke="rgba(26,23,20,.07)" strokeWidth="1" />
          </pattern>
        </defs>
        <rect fill="#E6DCC9" height="150" width="320" />
        <rect fill={`url(#grid-${accent})`} height="150" width="320" />
        {path ? (
          <>
            <path
              d={path}
              fill="none"
              stroke="#EFE7DA"
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth="7"
            />
            <path
              d={path}
              fill="none"
              stroke={stroke}
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth="2.6"
            />
            {dots.map(([x, y], index) => (
              <circle cx={x} cy={y} fill="#EFE7DA" key={index} r="3" stroke={stroke} strokeWidth="1.4" />
            ))}
            {start && <circle cx={start[0]} cy={start[1]} fill={stroke} r="5.5" />}
            {end && (
              <>
                <circle cx={end[0]} cy={end[1]} fill="#EFE7DA" r="6.5" stroke={stroke} strokeWidth="2" />
                <circle cx={end[0]} cy={end[1]} fill={stroke} r="2" />
              </>
            )}
          </>
        ) : (
          <text
            fill="rgba(26,23,20,.35)"
            fontFamily="JetBrains Mono, monospace"
            fontSize="9"
            letterSpacing="2"
            textAnchor="middle"
            x="160"
            y="78"
          >
            СХЕМА ПОЯВИТСЯ ПОСЛЕ ЗАГРУЗКИ
          </text>
        )}
      </svg>
    </div>
  );
}

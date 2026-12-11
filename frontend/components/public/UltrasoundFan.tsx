/**
 * Abanico de ecografía (sector de un transductor convexo): el motivo visual de la portada.
 * Decorativo: aria-hidden. El barrido se ejecuta una vez y respeta "reducir movimiento" (globals.css).
 */
export default function UltrasoundFan({ className = "" }: { className?: string }) {
    const arcs = [120, 170, 220, 270, 320];
    return (
        <svg viewBox="0 0 400 360" className={className} aria-hidden="true" focusable="false">
            <defs>
                <linearGradient id="fan-fill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="var(--color-indigo-100)" />
                    <stop offset="100%" stopColor="var(--color-violet-50)" />
                </linearGradient>
                <clipPath id="fan-clip">
                    <path d="M200 20 L392 300 A230 230 0 0 1 8 300 Z" />
                </clipPath>
            </defs>

            {/* Sector */}
            <path d="M200 20 L392 300 A230 230 0 0 1 8 300 Z" fill="url(#fan-fill)" />

            <g clipPath="url(#fan-clip)">
                {/* Arcos de profundidad, como en la pantalla del ecógrafo */}
                {arcs.map((r) => (
                    <circle key={r} cx="200" cy="20" r={r} fill="none" stroke="var(--color-indigo-200)" strokeWidth="1" />
                ))}
                {/* Línea de barrido */}
                <g className="scan-sweep">
                    <line x1="200" y1="20" x2="200" y2="360" stroke="var(--color-violet-400)" strokeWidth="2" strokeLinecap="round" />
                </g>
            </g>

            {/* Marcas de escala a la izquierda */}
            {[80, 130, 180, 230, 280].map((y) => (
                <line key={y} x1="36" x2="46" y1={y} y2={y} stroke="var(--color-slate-300)" strokeWidth="1.5" />
            ))}
            {/* Transductor */}
            <rect x="170" y="4" width="60" height="18" rx="9" fill="var(--color-indigo-700)" />
        </svg>
    );
}

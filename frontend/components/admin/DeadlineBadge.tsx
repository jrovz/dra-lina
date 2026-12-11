/** Días hábiles restantes de una solicitud de datos: rojo si venció o faltan ≤ 2, ámbar si faltan ≤ 5. */
export default function DeadlineBadge({ daysLeft }: { daysLeft: number | null }) {
    if (daysLeft === null) return <span className="text-slate-600">Cerrada</span>;
    let text: string;
    if (daysLeft < 0) text = `Vencida hace ${-daysLeft} día${daysLeft === -1 ? "" : "s"} hábil${daysLeft === -1 ? "" : "es"}`;
    else if (daysLeft === 0) text = "Vence hoy";
    else text = `Faltan ${daysLeft} día${daysLeft === 1 ? "" : "s"} hábil${daysLeft === 1 ? "" : "es"}`;
    const tone = daysLeft <= 2 ? "bg-red-100 text-red-900" : daysLeft <= 5 ? "bg-amber-100 text-amber-900" : "bg-emerald-50 text-emerald-900";
    return <span className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-bold ${tone}`}>{text}</span>;
}

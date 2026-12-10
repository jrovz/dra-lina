import { format } from "date-fns";
import { es } from "date-fns/locale";

/** "lunes 14 de diciembre" (fecha local, sin desplazamientos de zona). */
export function formatLongDate(isoDate: string): string {
    return format(new Date(`${isoDate}T12:00:00`), "EEEE d 'de' MMMM", { locale: es });
}

/** "8:30 a. m." a partir de "08:30". */
export function formatTime(hhmm: string): string {
    const [h, m] = hhmm.split(":").map(Number);
    const suffix = h < 12 ? "a. m." : "p. m.";
    const hour12 = h % 12 === 0 ? 12 : h % 12;
    return `${hour12}:${String(m).padStart(2, "0")} ${suffix}`;
}

/** Precio en pesos colombianos: "$80.000". */
export function formatPrice(value: number): string {
    return new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 }).format(value);
}

export const WEEKDAYS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"];

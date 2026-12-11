/** Estados de cita tal como los guarda el backend (AppointmentStatus), con texto legible. */
export const APPOINTMENT_STATUSES = [
    { value: "pendiente_confirmacion", label: "Pendiente", className: "bg-amber-50 text-amber-800" },
    { value: "confirmada", label: "Confirmada", className: "bg-emerald-50 text-emerald-800" },
    { value: "completada", label: "Completada", className: "bg-indigo-50 text-indigo-800" },
    { value: "no_asistio", label: "No asistió", className: "bg-slate-100 text-slate-700" },
    { value: "cancelada", label: "Cancelada", className: "bg-red-50 text-red-800" },
] as const;

export function statusLabel(value: string) {
    return APPOINTMENT_STATUSES.find((s) => s.value === value)?.label ?? value;
}

export function statusClass(value: string) {
    return APPOINTMENT_STATUSES.find((s) => s.value === value)?.className ?? "bg-slate-100 text-slate-700";
}

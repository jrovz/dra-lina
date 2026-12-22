"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiErrorMessage, fetchDoctorSchedule, updateDoctorSchedule } from "@/lib/api";
import { WEEKDAYS } from "@/lib/format";
import type { DaySchedule, DoctorSchedule, TimeRange } from "@/lib/types";

const DEFAULT_RANGE: TimeRange = { start_time: "08:00", end_time: "12:00" };
const MAX_RANGES = 6;

/** Los días sin horas guardadas parten de una franja por defecto. */
function withDefaults(saved: DoctorSchedule): DoctorSchedule {
    return { ...saved, days: saved.days.map((d) => ({ ...d, ranges: d.ranges.length ? d.ranges : [DEFAULT_RANGE] })) };
}

/** Problema del día que impide guardar, o "" si está bien. */
function dayError(day: DaySchedule): string {
    if (!day.is_active) return "";
    if (day.ranges.some((r) => !r.start_time || !r.end_time)) return "Completa las horas de cada franja.";
    if (day.ranges.some((r) => r.start_time >= r.end_time)) return "La hora de fin debe ser posterior al inicio.";
    const sorted = [...day.ranges].sort((a, b) => a.start_time.localeCompare(b.start_time));
    if (sorted.some((r, i) => i > 0 && r.start_time < sorted[i - 1].end_time)) return "Las franjas se solapan.";
    return "";
}

/** Horario semanal de un médico: qué días atiende y en qué franjas. */
export default function ScheduleEditor({ doctorId, doctorName }: { doctorId: number; doctorName: string }) {
    const { data, isLoading, isError } = useQuery({
        queryKey: ["doctor-schedule", doctorId],
        queryFn: () => fetchDoctorSchedule(doctorId),
    });
    if (isLoading) return <p className="text-slate-600">Cargando el horario…</p>;
    if (isError || !data) return <p className="text-red-700">No se pudo cargar el horario.</p>;
    return <ScheduleForm doctorId={doctorId} doctorName={doctorName} initial={withDefaults(data.data)} />;
}

function ScheduleForm({ doctorId, doctorName, initial }: { doctorId: number; doctorName: string; initial: DoctorSchedule }) {
    const queryClient = useQueryClient();
    const [schedule, setSchedule] = useState<DoctorSchedule>(initial);
    const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

    const save = useMutation({
        mutationFn: () => updateDoctorSchedule(doctorId, schedule),
        onSuccess: () => {
            setMessage({ kind: "ok", text: "Horario guardado." });
            queryClient.invalidateQueries({ queryKey: ["doctor-schedule", doctorId] });
        },
        onError: (err) => setMessage({ kind: "error", text: apiErrorMessage(err, "No se pudo guardar el horario.") }),
    });

    function updateDay(i: number, patch: Partial<DaySchedule>) {
        setMessage(null);
        setSchedule((prev) => ({ ...prev, days: prev.days.map((d, j) => (j === i ? { ...d, ...patch } : d)) }));
    }

    function updateRange(i: number, r: number, patch: Partial<TimeRange>) {
        updateDay(i, { ranges: schedule.days[i].ranges.map((range, k) => (k === r ? { ...range, ...patch } : range)) });
    }

    function addRange(i: number) {
        const { ranges } = schedule.days[i];
        // Lo habitual es añadir la tarde; si ya hay algo por la tarde, se deja en blanco
        const afternoon = ranges.every((r) => r.end_time && r.end_time <= "14:00");
        updateDay(i, { ranges: [...ranges, afternoon ? { start_time: "14:00", end_time: "18:00" } : { start_time: "", end_time: "" }] });
    }

    const invalid = schedule.days.some((d) => dayError(d));
    const timeInput = "min-h-11 rounded-lg border border-slate-300 px-3 text-slate-900";

    return (
        <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
            <fieldset>
                <legend className="font-bold text-slate-900">Días y horas de atención de {doctorName}</legend>
                <p className="mt-1 text-slate-600">Añade otra franja para dejar libre una pausa, como el almuerzo.</p>
                <div className="mt-3 divide-y divide-slate-200 rounded-xl border border-slate-200">
                    {schedule.days.map((d, i) => {
                        const id = `dia-${doctorId}-${i}`;
                        const error = dayError(d);
                        return (
                            <div key={i} className="flex flex-wrap items-start gap-x-4 gap-y-2 px-4 py-3">
                                <div className="flex min-h-11 w-36 items-center gap-3">
                                    <input id={id} type="checkbox" checked={d.is_active}
                                        onChange={(e) => updateDay(i, { is_active: e.target.checked })}
                                        className="h-5 w-5 accent-indigo-600" />
                                    <label htmlFor={id} className="font-medium text-slate-900">{WEEKDAYS[i]}</label>
                                </div>
                                {d.is_active ? (
                                    <div className="space-y-2">
                                        {d.ranges.map((range, r) => {
                                            const name = `${WEEKDAYS[i]}, franja ${r + 1}`;
                                            return (
                                                <div key={r} className="flex flex-wrap items-center gap-2">
                                                    <input type="time" aria-label={`${name}: inicio`} value={range.start_time}
                                                        onChange={(e) => updateRange(i, r, { start_time: e.target.value })}
                                                        aria-invalid={!!error} aria-describedby={error ? `${id}-error` : undefined}
                                                        className={timeInput} />
                                                    <span className="text-slate-600">a</span>
                                                    <input type="time" aria-label={`${name}: fin`} value={range.end_time}
                                                        onChange={(e) => updateRange(i, r, { end_time: e.target.value })}
                                                        aria-invalid={!!error} aria-describedby={error ? `${id}-error` : undefined}
                                                        className={timeInput} />
                                                    {d.ranges.length > 1 && (
                                                        <button type="button" aria-label={`Quitar ${name}`}
                                                            onClick={() => updateDay(i, { ranges: d.ranges.filter((_, k) => k !== r) })}
                                                            className="min-h-11 px-2 font-bold text-red-700 hover:text-red-800">Quitar</button>
                                                    )}
                                                </div>
                                            );
                                        })}
                                        {error && <p id={`${id}-error`} className="text-sm font-medium text-red-700">{error}</p>}
                                        {d.ranges.length < MAX_RANGES && (
                                            <button type="button" aria-label={`Añadir franja al ${WEEKDAYS[i]}`} onClick={() => addRange(i)}
                                                className="min-h-10 text-sm font-bold text-indigo-700 hover:underline">Añadir franja</button>
                                        )}
                                    </div>
                                ) : (
                                    <span className="flex min-h-11 items-center text-slate-600">No atiende</span>
                                )}
                            </div>
                        );
                    })}
                </div>
            </fieldset>
            <label className="mt-4 flex items-start gap-3 text-slate-900">
                <input type="checkbox" checked={schedule.works_holidays}
                    onChange={(e) => { setMessage(null); setSchedule({ ...schedule, works_holidays: e.target.checked }); }}
                    className="mt-0.5 h-5 w-5 shrink-0 accent-indigo-600" />
                <span>
                    <span className="block font-medium">Atiende en festivos</span>
                    <span className="block text-slate-600">Sin marcar, los festivos nacionales se cierran solos.</span>
                </span>
            </label>
            <div className="mt-4 flex flex-wrap items-center gap-4">
                <button type="submit" disabled={save.isPending || invalid}
                    className="inline-flex min-h-11 items-center rounded-full bg-indigo-700 px-6 font-bold text-white hover:bg-indigo-800 disabled:opacity-60">
                    {save.isPending ? "Guardando…" : "Guardar horario"}
                </button>
                <p role="status" className={message?.kind === "error" ? "font-medium text-red-700" : "text-emerald-800"}>
                    {message?.text}
                </p>
            </div>
        </form>
    );
}

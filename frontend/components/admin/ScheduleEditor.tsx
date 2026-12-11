"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiErrorMessage, fetchDoctorSchedule, updateDoctorSchedule } from "@/lib/api";
import { WEEKDAYS } from "@/lib/format";
import type { DaySchedule } from "@/lib/types";

const emptyWeek = (): DaySchedule[] =>
    WEEKDAYS.map((_, i) => ({ day_of_week: i, is_active: false, start_time: "08:00", end_time: "17:00" }));

/** Completa la semana con valores por defecto para los días sin horario guardado. */
function toWeek(saved: DaySchedule[]): DaySchedule[] {
    const week = emptyWeek();
    for (const d of saved) {
        week[d.day_of_week] = {
            ...d,
            start_time: d.start_time ?? week[d.day_of_week].start_time,
            end_time: d.end_time ?? week[d.day_of_week].end_time,
        };
    }
    return week;
}

/** Horario semanal de un médico: qué días atiende y en qué franja. */
export default function ScheduleEditor({ doctorId, doctorName }: { doctorId: number; doctorName: string }) {
    const { data, isLoading, isError } = useQuery({
        queryKey: ["doctor-schedule", doctorId],
        queryFn: () => fetchDoctorSchedule(doctorId),
    });
    if (isLoading) return <p className="text-slate-600">Cargando el horario…</p>;
    if (isError || !data) return <p className="text-red-700">No se pudo cargar el horario.</p>;
    return <ScheduleForm doctorId={doctorId} doctorName={doctorName} initial={toWeek(data.data)} />;
}

function ScheduleForm({ doctorId, doctorName, initial }: { doctorId: number; doctorName: string; initial: DaySchedule[] }) {
    const queryClient = useQueryClient();
    const [days, setDays] = useState<DaySchedule[]>(initial);
    const [message, setMessage] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

    const save = useMutation({
        mutationFn: () => updateDoctorSchedule(doctorId, days),
        onSuccess: () => {
            setMessage({ kind: "ok", text: "Horario guardado." });
            queryClient.invalidateQueries({ queryKey: ["doctor-schedule", doctorId] });
        },
        onError: (err) => setMessage({ kind: "error", text: apiErrorMessage(err, "No se pudo guardar el horario.") }),
    });

    function update(i: number, patch: Partial<DaySchedule>) {
        setMessage(null);
        setDays((prev) => prev.map((d, j) => (j === i ? { ...d, ...patch } : d)));
    }

    const invalid = days.some((d) => d.is_active && (!d.start_time || !d.end_time || d.start_time >= d.end_time));

    return (
        <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
            <fieldset>
                <legend className="font-bold text-slate-900">Días y horas de atención de {doctorName}</legend>
                <div className="mt-3 divide-y divide-slate-200 rounded-xl border border-slate-200">
                    {days.map((d, i) => {
                        const id = `dia-${doctorId}-${i}`;
                        const badRange = d.is_active && !!d.start_time && !!d.end_time && d.start_time >= d.end_time;
                        return (
                            <div key={i} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
                                <div className="flex w-36 items-center gap-3">
                                    <input id={id} type="checkbox" checked={d.is_active}
                                        onChange={(e) => update(i, { is_active: e.target.checked })}
                                        className="h-5 w-5 accent-indigo-600" />
                                    <label htmlFor={id} className="font-medium text-slate-900">{WEEKDAYS[i]}</label>
                                </div>
                                {d.is_active ? (
                                    <div className="flex flex-wrap items-center gap-2">
                                        <label htmlFor={`${id}-ini`} className="sr-only">Hora de inicio del {WEEKDAYS[i]}</label>
                                        <input id={`${id}-ini`} type="time" value={d.start_time ?? ""}
                                            onChange={(e) => update(i, { start_time: e.target.value })}
                                            aria-invalid={badRange}
                                            className="min-h-11 rounded-lg border border-slate-300 px-3 text-slate-900" />
                                        <span className="text-slate-600">a</span>
                                        <label htmlFor={`${id}-fin`} className="sr-only">Hora de fin del {WEEKDAYS[i]}</label>
                                        <input id={`${id}-fin`} type="time" value={d.end_time ?? ""}
                                            onChange={(e) => update(i, { end_time: e.target.value })}
                                            aria-invalid={badRange}
                                            className="min-h-11 rounded-lg border border-slate-300 px-3 text-slate-900" />
                                        {badRange && <span className="text-sm font-medium text-red-700">La hora de fin debe ser posterior al inicio.</span>}
                                    </div>
                                ) : (
                                    <span className="text-slate-600">No atiende</span>
                                )}
                            </div>
                        );
                    })}
                </div>
            </fieldset>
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

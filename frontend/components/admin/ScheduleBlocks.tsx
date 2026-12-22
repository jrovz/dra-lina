"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiErrorMessage, createScheduleBlock, deleteScheduleBlock, fetchScheduleBlocks } from "@/lib/api";
import { formatLongDate } from "@/lib/format";
import type { Doctor, ScheduleBlock } from "@/lib/types";

const EMPTY = { doctor_id: "", start_date: "", end_date: "", reason: "" };

function dates(b: ScheduleBlock) {
    const year = b.end_date.slice(0, 4);
    return b.start_date === b.end_date
        ? `${formatLongDate(b.start_date)} de ${year}`
        : `Del ${formatLongDate(b.start_date)} al ${formatLongDate(b.end_date)} de ${year}`;
}

/** Vacaciones, congresos y otros días completos en los que no se atiende. */
export default function ScheduleBlocks({ doctors }: { doctors: Doctor[] }) {
    const queryClient = useQueryClient();
    const [form, setForm] = useState(EMPTY);
    const { data, isLoading, isError } = useQuery({ queryKey: ["schedule-blocks"], queryFn: fetchScheduleBlocks });
    const blocks = data?.data ?? [];
    const refresh = () => queryClient.invalidateQueries({ queryKey: ["schedule-blocks"] });

    const create = useMutation({
        mutationFn: () => createScheduleBlock({
            doctor_id: form.doctor_id ? Number(form.doctor_id) : null,
            start_date: form.start_date, end_date: form.end_date || form.start_date,
            reason: form.reason.trim() || undefined,
        }),
        onSuccess: () => { setForm(EMPTY); refresh(); },
    });
    const remove = useMutation({ mutationFn: deleteScheduleBlock, onSuccess: refresh });
    const failed = create.isError ? create.error : remove.isError ? remove.error : null;

    const input = "w-full min-h-11 rounded-xl border border-slate-300 bg-white px-3 text-slate-900 focus:border-indigo-600";
    const label = "mb-1 block font-bold text-slate-700";

    return (
        <section aria-labelledby="titulo-bloqueos" className="mt-8 rounded-2xl border border-slate-200 bg-white p-5">
            <h2 id="titulo-bloqueos" className="text-lg font-bold text-slate-900">Días sin atención</h2>
            <p className="mt-1 text-slate-600">Vacaciones, congresos u otros días cerrados. Los festivos nacionales ya se cierran solos.</p>

            <form onSubmit={(e) => { e.preventDefault(); remove.reset(); create.mutate(); }} className="mt-4 grid gap-4 sm:grid-cols-2">
                <div>
                    <label htmlFor="bloqueo-desde" className={label}>Desde</label>
                    <input id="bloqueo-desde" type="date" required value={form.start_date}
                        onChange={(e) => setForm({ ...form, start_date: e.target.value })} className={input} />
                </div>
                <div>
                    <label htmlFor="bloqueo-hasta" className={label}>Hasta (incluido)</label>
                    <input id="bloqueo-hasta" type="date" min={form.start_date || undefined} value={form.end_date}
                        aria-describedby="bloqueo-hasta-ayuda"
                        onChange={(e) => setForm({ ...form, end_date: e.target.value })} className={input} />
                    <p id="bloqueo-hasta-ayuda" className="mt-1 text-sm text-slate-600">Déjalo vacío para un solo día.</p>
                </div>
                <div>
                    <label htmlFor="bloqueo-medico" className={label}>Quién no atiende</label>
                    <select id="bloqueo-medico" value={form.doctor_id}
                        onChange={(e) => setForm({ ...form, doctor_id: e.target.value })} className={input}>
                        <option value="">Todo el consultorio</option>
                        {doctors.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                    </select>
                </div>
                <div>
                    <label htmlFor="bloqueo-motivo" className={label}>Motivo (opcional)</label>
                    <input id="bloqueo-motivo" maxLength={100} value={form.reason} aria-describedby="bloqueo-motivo-ayuda"
                        onChange={(e) => setForm({ ...form, reason: e.target.value })} className={input} />
                    <p id="bloqueo-motivo-ayuda" className="mt-1 text-sm text-slate-600">Solo se ve en el panel.</p>
                </div>
                <div className="sm:col-span-2">
                    <button type="submit" disabled={create.isPending}
                        className="inline-flex min-h-11 items-center rounded-full bg-indigo-700 px-6 font-bold text-white hover:bg-indigo-800 disabled:opacity-60">
                        {create.isPending ? "Bloqueando…" : "Bloquear días"}
                    </button>
                </div>
            </form>

            {failed && <p role="alert" className="mt-4 font-medium text-red-700">{apiErrorMessage(failed, "No se pudo guardar el cambio.")}</p>}

            <div aria-live="polite" className="mt-5 border-t border-slate-200 pt-4">
                {isLoading ? <p className="text-slate-600">Cargando…</p>
                    : isError ? <p className="text-red-700">No se pudieron cargar los días bloqueados.</p>
                    : blocks.length === 0 ? <p className="text-slate-600">No hay días bloqueados.</p>
                    : (
                        <ul className="divide-y divide-slate-200">
                            {blocks.map((b) => (
                                <li key={b.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                                    <div>
                                        <p className="font-bold text-slate-900 first-letter:uppercase">{dates(b)}</p>
                                        <p className="text-slate-600">{b.doctor_name ?? "Todo el consultorio"}{b.reason && ` · ${b.reason}`}</p>
                                        {b.active_appointments > 0 && (
                                            <p className="font-medium text-amber-800">
                                                {b.active_appointments === 1 ? "Hay 1 cita activa" : `Hay ${b.active_appointments} citas activas`} en esos días: reprográmala{b.active_appointments === 1 ? "" : "s"} o cancélala{b.active_appointments === 1 ? "" : "s"} en «Citas».
                                            </p>
                                        )}
                                    </div>
                                    <button type="button" aria-label={`Desbloquear: ${dates(b)}`} disabled={remove.isPending}
                                        onClick={() => { create.reset(); remove.mutate(b.id); }}
                                        className="min-h-11 px-3 font-bold text-red-700 hover:text-red-800">Desbloquear</button>
                                </li>
                            ))}
                        </ul>
                    )}
            </div>
        </section>
    );
}

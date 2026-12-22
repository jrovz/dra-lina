"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { ApiError, apiErrorMessage, fetchAdminDoctors, fetchRescheduleSlots, rescheduleAppointment } from "@/lib/api";
import { formatLongDate, formatTime } from "@/lib/format";
import type { Appointment } from "@/lib/types";

/** Mueve una cita a otra hora libre, con el mismo médico o con otro. */
export default function RescheduleForm({ appointment, onClose, onDone }: {
    appointment: Appointment; onClose: () => void; onDone: (message: string) => void;
}) {
    const queryClient = useQueryClient();
    const [doctorId, setDoctorId] = useState<number | null>(appointment.doctor_id ?? null);
    const [date, setDate] = useState("");
    const [time, setTime] = useState("");
    const headingRef = useRef<HTMLHeadingElement>(null);
    useEffect(() => { headingRef.current?.focus(); }, []);

    const { data: doctorsRes } = useQuery({ queryKey: ["admin-doctors"], queryFn: fetchAdminDoctors });
    const slotsQuery = useQuery({
        queryKey: ["reschedule-slots", appointment.id, doctorId, date],
        queryFn: () => fetchRescheduleSlots(appointment.id, date, doctorId!),
        enabled: !!doctorId && !!date,
        staleTime: 0,
    });
    const slots = slotsQuery.data?.data ?? [];
    const closed = slotsQuery.data?.closed;
    const detail = slotsQuery.data?.closed_detail;

    const save = useMutation({
        mutationFn: () => rescheduleAppointment(appointment.id, { date, time, doctor_id: doctorId! }),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ["admin-appointments"] });
            queryClient.invalidateQueries({ queryKey: ["reschedule-slots"] });
            queryClient.invalidateQueries({ queryKey: ["schedule-blocks"] });
            onDone(`Cita de ${appointment.patient_name} movida al ${formatLongDate(date)}, ${formatTime(time)}. Avísale del cambio: el sistema no envía mensajes.`);
        },
        onError: (err) => {
            if (err instanceof ApiError && err.status === 409) {
                setTime("");
                queryClient.invalidateQueries({ queryKey: ["reschedule-slots"] });
            }
        },
    });

    const input = "w-full min-h-11 rounded-xl border border-slate-300 bg-white px-3 text-slate-900 focus:border-indigo-600";
    const title = `reprogramar-${appointment.id}`;

    return (
        <section aria-labelledby={title} className="mt-6 rounded-2xl border border-indigo-200 bg-white p-5">
            <h2 id={title} ref={headingRef} tabIndex={-1} className="text-lg font-bold text-slate-900 focus:outline-none">
                Reprogramar la cita de {appointment.patient_name}
            </h2>
            <p className="mt-1 text-slate-600">
                {appointment.service_name}. Ahora: {formatLongDate(appointment.start_time.slice(0, 10))}, {formatTime(appointment.start_time.slice(11, 16))}, {appointment.doctor_name}.
            </p>
            <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
                <div className="mt-4 grid gap-4 sm:grid-cols-2">
                    <div>
                        <label htmlFor="reprogramar-medico" className="mb-1 block font-bold text-slate-700">Médico</label>
                        <select id="reprogramar-medico" required value={doctorId ?? ""} className={input}
                            onChange={(e) => { setDoctorId(Number(e.target.value) || null); setTime(""); save.reset(); }}>
                            <option value="">Elige un médico</option>
                            {(doctorsRes?.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                        </select>
                    </div>
                    <div>
                        <label htmlFor="reprogramar-dia" className="mb-1 block font-bold text-slate-700">Nuevo día</label>
                        <input id="reprogramar-dia" type="date" required min={format(new Date(), "yyyy-MM-dd")} value={date} className={input}
                            onChange={(e) => { setDate(e.target.value); setTime(""); save.reset(); }} />
                    </div>
                </div>
                {doctorId && date && (
                    <fieldset className="mt-4">
                        <legend className="font-bold text-slate-900">Horas libres el {formatLongDate(date)}</legend>
                        <div aria-live="polite">
                            {slotsQuery.isLoading ? <p className="mt-2 text-slate-600">Consultando la agenda…</p>
                                : slotsQuery.isError ? <p className="mt-2 text-red-700">{apiErrorMessage(slotsQuery.error, "No se pudo consultar la agenda.")}</p>
                                : slots.length === 0 ? (
                                    <p className="mt-2 text-slate-700">
                                        {closed === "festivo" ? `Es festivo: ${detail}.`
                                            : closed === "bloqueo" ? `Día bloqueado${detail ? `: ${detail}` : ""}.`
                                            : "No hay horas libres ese día."}
                                    </p>
                                ) : (
                                    <div className="mt-2 flex flex-wrap gap-2">
                                        {slots.map((slot) => (
                                            <label key={slot} className={`flex min-h-11 cursor-pointer items-center rounded-xl border px-4 font-bold has-[:focus-visible]:outline has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-indigo-600 has-[:focus-visible]:outline-offset-2 ${
                                                time === slot ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-300 bg-white text-slate-800 hover:border-indigo-400"}`}>
                                                <input type="radio" name="nueva-hora" value={slot} className="sr-only"
                                                    checked={time === slot} onChange={() => setTime(slot)} />
                                                {formatTime(slot)}
                                            </label>
                                        ))}
                                    </div>
                                )}
                        </div>
                    </fieldset>
                )}
                {save.isError && <p role="alert" className="mt-4 font-medium text-red-700">{apiErrorMessage(save.error, "No se pudo reprogramar la cita.")}</p>}
                <div className="mt-5 flex flex-wrap gap-3">
                    <button type="submit" disabled={!time || save.isPending}
                        className="inline-flex min-h-11 items-center rounded-full bg-indigo-700 px-6 font-bold text-white hover:bg-indigo-800 disabled:opacity-60">
                        {save.isPending ? "Guardando…" : "Mover la cita"}
                    </button>
                    <button type="button" onClick={onClose} className="min-h-11 rounded-full px-5 font-bold text-slate-700 hover:bg-slate-100">Cerrar</button>
                </div>
            </form>
        </section>
    );
}

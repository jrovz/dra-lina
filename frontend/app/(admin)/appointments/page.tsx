"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { apiErrorMessage, fetchAdminAppointments, updateAppointmentStatus } from "@/lib/api";
import RescheduleForm from "@/components/admin/RescheduleForm";
import type { Appointment } from "@/lib/types";
import { APPOINTMENT_STATUSES, statusClass, statusLabel } from "@/lib/appointmentStatus";
import { format } from "date-fns";
import { es } from "date-fns/locale";

export default function AppointmentsPage() {
    const [page, setPage] = useState(1);
    const [filterStatus, setFilterStatus] = useState("");
    const [moving, setMoving] = useState<Appointment | null>(null);
    const [notice, setNotice] = useState("");
    const queryClient = useQueryClient();

    const { data, isLoading } = useQuery({
        queryKey: ["admin-appointments", page, filterStatus],
        queryFn: () => fetchAdminAppointments(page, undefined, filterStatus || undefined),
    });

    const statusMut = useMutation({
        mutationFn: ({ id, status }: { id: number; status: string }) => updateAppointmentStatus(id, status),
        onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin-appointments"] }),
    });

    const appointments = data?.data || [];
    const pagination = data?.pagination;

    return (
        <div>
            <div className="flex items-center justify-between">
                <h1 className="text-2xl font-extrabold text-slate-900">Citas</h1>
                <label htmlFor="filtro-estado" className="sr-only">Filtrar por estado</label>
                <select id="filtro-estado" value={filterStatus} onChange={(e) => { setFilterStatus(e.target.value); setPage(1); }}
                    className="min-h-11 px-3 border border-slate-300 rounded-xl bg-white text-slate-900 focus:border-indigo-600">
                    <option value="">Todas</option>
                    {APPOINTMENT_STATUSES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
                </select>
            </div>

            {statusMut.isError && (
                <p role="alert" className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4 font-medium text-red-800">
                    {apiErrorMessage(statusMut.error, "No se pudo cambiar el estado de la cita.")}
                </p>
            )}

            <p role="status" className={notice ? "mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-4 font-medium text-emerald-900" : "sr-only"}>{notice}</p>
            {moving && (
                <RescheduleForm key={moving.id} appointment={moving} onClose={() => setMoving(null)}
                    onDone={(message) => { setMoving(null); setNotice(message); }} />
            )}

            <div className="mt-6 bg-white rounded-2xl border border-slate-100 overflow-x-auto">
                <table className="w-full min-w-[960px]">
                    <caption className="sr-only">Citas registradas</caption>
                    <thead className="bg-slate-50 text-sm text-slate-700">
                        <tr>
                            <th scope="col" className="text-left px-5 py-3 font-bold">Paciente</th>
                            <th scope="col" className="text-left px-5 py-3 font-bold">Contacto</th>
                            <th scope="col" className="text-left px-5 py-3 font-bold">Servicio</th>
                            <th scope="col" className="text-left px-5 py-3 font-bold">Médico</th>
                            <th scope="col" className="text-left px-5 py-3 font-bold">Fecha</th>
                            <th scope="col" className="text-left px-5 py-3 font-bold">Estado</th>
                            <th scope="col" className="text-right px-5 py-3 font-bold">Cambiar estado</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-50">
                        {isLoading ? [...Array(5)].map((_, i) => (
                            <tr key={i}><td colSpan={7} className="px-5 py-4"><div className="h-4 bg-slate-100 rounded animate-pulse" /></td></tr>
                        )) : appointments.map((appt) => (
                            <tr key={appt.id} className="hover:bg-slate-50/50">
                                <td className="px-5 py-3 text-sm">
                                    <span className="flex flex-wrap items-center gap-2">
                                        {appt.patient_id
                                            ? <Link href={`/patients/${appt.patient_id}`} className="font-medium text-indigo-700 underline-offset-2 hover:underline">{appt.patient_name}</Link>
                                            : <span className="font-medium text-slate-900">{appt.patient_name}</span>}
                                        {appt.is_minor && (
                                            <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-bold text-amber-900">
                                                Menor
                                            </span>
                                        )}
                                    </span>
                                    {appt.booked_name && <span className="block text-amber-800">Reservó como: {appt.booked_name}</span>}
                                    {appt.patient_document && <span className="block text-slate-600">Doc. {appt.patient_document}</span>}
                                </td>
                                <td className="px-5 py-3 text-sm text-slate-700">
                                    {appt.is_minor ? (
                                        <>
                                            <span className="block font-medium text-slate-900">{appt.contact_name ?? "Sin responsable registrado"}</span>
                                            {appt.contact_relationship && <span className="block">{appt.contact_relationship} · acompaña al menor</span>}
                                        </>
                                    ) : null}
                                    {appt.contact_phone
                                        ? <a href={`tel:${appt.contact_phone}`} className="font-medium text-indigo-700 underline-offset-2 hover:underline">{appt.contact_phone}</a>
                                        : <span className="text-slate-600">Sin celular</span>}
                                    {appt.record_phone && <span className="block text-amber-800">En la ficha: {appt.record_phone}</span>}
                                </td>
                                <td className="px-5 py-3 text-sm text-slate-700">{appt.service_name}</td>
                                <td className="px-5 py-3 text-sm text-slate-700">{appt.doctor_name}</td>
                                <td className="px-5 py-3 text-sm text-slate-700">
                                    {appt.start_time && format(new Date(appt.start_time), "d MMM yyyy HH:mm", { locale: es })}
                                </td>
                                <td className="px-5 py-3">
                                    <span className={`px-2 py-0.5 rounded-full text-xs font-bold ${statusClass(appt.status)}`}>
                                        {statusLabel(appt.status)}
                                    </span>
                                </td>
                                <td className="px-5 py-3 text-right">
                                    <select value={appt.status} aria-label={`Estado de la cita de ${appt.patient_name}`}
                                        onChange={(e) => statusMut.mutate({ id: appt.id, status: e.target.value })}
                                        className="min-h-10 text-sm border border-slate-300 rounded-lg bg-white px-2 focus:border-indigo-600">
                                        {APPOINTMENT_STATUSES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
                                    </select>
                                    {(appt.status === "pendiente_confirmacion" || appt.status === "confirmada") && (
                                        <button type="button" aria-label={`Reprogramar la cita de ${appt.patient_name}`}
                                            onClick={() => { setNotice(""); setMoving(appt); }}
                                            className="mt-1 block w-full min-h-10 text-sm font-bold text-indigo-700 hover:underline">Reprogramar</button>
                                    )}
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>

            {pagination && pagination.pages > 1 && (
                <nav aria-label="Páginas de citas" className="mt-4 flex justify-center gap-2">
                    {Array.from({ length: pagination.pages }, (_, i) => i + 1).map((p) => (
                        <button key={p} type="button" onClick={() => setPage(p)} aria-current={p === page ? "page" : undefined} aria-label={`Página ${p}`}
                            className={`min-h-11 min-w-11 rounded-full font-bold ${p === page ? "bg-indigo-700 text-white" : "text-slate-700 hover:bg-slate-100"}`}>
                            {p}
                        </button>
                    ))}
                </nav>
            )}
        </div>
    );
}

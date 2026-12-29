"use client";

import { Suspense, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { apiErrorMessage, fetchAdminAppointments, markSicme, updateAppointmentStatus } from "@/lib/api";
import NewAppointmentForm from "@/components/admin/NewAppointmentForm";
import RescheduleForm from "@/components/admin/RescheduleForm";
import SicmeForm, { SICME_LABELS } from "@/components/admin/SicmeForm";
import type { Appointment } from "@/lib/types";
import { APPOINTMENT_STATUSES, statusClass, statusLabel } from "@/lib/appointmentStatus";
import { format } from "date-fns";
import { es } from "date-fns/locale";

type OpenForm = { kind: "sicme" | "mover"; appt: Appointment } | { kind: "nueva" };

const formKey = (form: OpenForm) => form.kind === "nueva" ? "nueva" : `${form.kind}-${form.appt.id}`;

export default function AppointmentsPage() {
    return <Suspense><Appointments /></Suspense>;
}

function Appointments() {
    const [page, setPage] = useState(1);
    const [filterStatus, setFilterStatus] = useState("");
    const [onlySicme, setOnlySicme] = useState(false);
    // La ficha abierta va también en la URL: así «atrás» la cierra en vez de salir de Citas
    const [openForm, setOpenForm] = useState<OpenForm | null>(null);
    const formParam = useSearchParams().get("ficha");
    const visible = openForm && formKey(openForm) === formParam ? openForm : null;
    const [notice, setNotice] = useState("");
    const queryClient = useQueryClient();

    const { data, isLoading } = useQuery({
        queryKey: ["admin-appointments", page, filterStatus, onlySicme],
        queryFn: () => fetchAdminAppointments(page, undefined, filterStatus || undefined, onlySicme),
    });

    const statusMut = useMutation({
        mutationFn: ({ id, status }: { id: number; status: string }) => updateAppointmentStatus(id, status),
        onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin-appointments"] }),
    });

    const { data: sicmePending } = useQuery({
        queryKey: ["admin-appointments", "sicme-total"],
        queryFn: () => fetchAdminAppointments(1, undefined, undefined, true),
    });
    const sicmeTotal = sicmePending?.pagination.total ?? 0;

    const undoSicme = useMutation({
        mutationFn: (appt: Appointment) => markSicme(appt, true),
        onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin-appointments"] }),
    });

    function showForm(form: OpenForm) {
        setNotice("");
        setOpenForm(form);
        const url = `?ficha=${formKey(form)}`;
        // Con otra ficha ya abierta se reemplaza: «atrás» vuelve siempre al listado
        if (formParam) window.history.replaceState(null, "", url);
        else window.history.pushState(null, "", url);
    }

    function closeForm(message = "") {
        setOpenForm(null);
        setNotice(message);
        window.history.back();
    }

    const appointments = data?.data || [];
    const pagination = data?.pagination;

    return (
        <div>
            <div className="flex flex-wrap items-center gap-3">
                <h1 className="mr-auto text-2xl font-extrabold text-slate-900">Citas</h1>
                <button type="button" onClick={() => showForm({ kind: "nueva" })}
                    className="inline-flex min-h-11 items-center rounded-full bg-indigo-700 px-5 font-bold text-white hover:bg-indigo-800">Nueva cita</button>
                <label htmlFor="filtro-estado" className="sr-only">Filtrar por estado</label>
                <select id="filtro-estado" value={filterStatus} onChange={(e) => { setFilterStatus(e.target.value); setPage(1); }}
                    className="min-h-11 px-3 border border-slate-300 rounded-xl bg-white text-slate-900 focus:border-indigo-600">
                    <option value="">Todas</option>
                    {APPOINTMENT_STATUSES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
                </select>
            </div>

            <label className="mt-4 inline-flex min-h-11 cursor-pointer items-center gap-3 font-medium text-slate-800">
                <input type="checkbox" checked={onlySicme} className="h-5 w-5 accent-indigo-700"
                    onChange={(e) => { setOnlySicme(e.target.checked); setFilterStatus(""); setPage(1); }} />
                Ver solo las pendientes de pasar a SICME ({sicmeTotal})
            </label>

            {undoSicme.isError && (
                <p role="alert" className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4 font-medium text-red-800">
                    {apiErrorMessage(undoSicme.error, "No se pudo deshacer la marca de SICME.")}
                </p>
            )}
            {statusMut.isError && (
                <p role="alert" className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4 font-medium text-red-800">
                    {apiErrorMessage(statusMut.error, "No se pudo cambiar el estado de la cita.")}
                </p>
            )}

            <p role="status" className={notice ? "mt-4 rounded-xl border border-emerald-200 bg-emerald-50 p-4 font-medium text-emerald-900" : "sr-only"}>{notice}</p>
            {visible?.kind === "nueva" && <NewAppointmentForm onClose={() => closeForm()} onDone={closeForm} />}
            {visible?.kind === "sicme" && visible.appt.sicme_action && (
                <SicmeForm key={visible.appt.id} appointment={visible.appt} action={visible.appt.sicme_action} onClose={() => closeForm()}
                    onDone={(message) => { setPage(1); closeForm(message); }} />
            )}
            {visible?.kind === "mover" && (
                <RescheduleForm key={visible.appt.id} appointment={visible.appt} onClose={() => closeForm()} onDone={closeForm} />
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
                                    {appt.sicme_action ? (
                                        <button type="button" aria-label={`${SICME_LABELS[appt.sicme_action]}: cita de ${appt.patient_name}`}
                                            onClick={() => showForm({ kind: "sicme", appt })}
                                            className="mt-1 block min-h-10 text-left text-sm font-bold text-indigo-700 hover:underline">
                                            {SICME_LABELS[appt.sicme_action]}
                                        </button>
                                    ) : appt.sicme_start_time && (
                                        <span className="mt-1 block text-sm text-slate-600">
                                            En SICME{" "}
                                            <button type="button" aria-label={`Deshacer: la cita de ${appt.patient_name} no está en SICME`}
                                                disabled={undoSicme.isPending} onClick={() => { setNotice(""); undoSicme.mutate(appt); }}
                                                className="min-h-10 font-bold text-indigo-700 hover:underline">Deshacer</button>
                                        </span>
                                    )}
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
                                            onClick={() => showForm({ kind: "mover", appt })}
                                            className="mt-1 block w-full min-h-10 text-sm font-bold text-indigo-700 hover:underline">Reprogramar</button>
                                    )}
                                </td>
                            </tr>
                        ))}
                        {!isLoading && onlySicme && appointments.length === 0 && (
                            <tr><td colSpan={7} className="px-5 py-6 text-slate-700">No queda ninguna cita por pasar a SICME.</td></tr>
                        )}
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

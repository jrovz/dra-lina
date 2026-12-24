"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { fetchAdminDoctors, deleteDoctor, apiErrorMessage } from "@/lib/api";
import DoctorForm from "@/components/admin/DoctorForm";
import ScheduleBlocks from "@/components/admin/ScheduleBlocks";
import ScheduleEditor from "@/components/admin/ScheduleEditor";

export default function DoctorsPage() {
    const [showForm, setShowForm] = useState(false);
    // Un solo panel abierto a la vez: los datos o el horario de un médico
    const [openPanel, setOpenPanel] = useState<{ id: number; panel: "datos" | "horario" } | null>(null);
    const queryClient = useQueryClient();

    const { data, isLoading } = useQuery({ queryKey: ["admin-doctors"], queryFn: fetchAdminDoctors });
    const doctors = data?.data || [];

    const deleteMut = useMutation({
        mutationFn: deleteDoctor,
        onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin-doctors"] }),
    });

    return (
        <div className="max-w-4xl">
            <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                    <h1 className="text-2xl font-extrabold text-slate-900">Médicos y horarios</h1>
                    <p className="mt-1 text-slate-600">Los horarios definen qué horas libres ven los pacientes al reservar.</p>
                </div>
                <button type="button" onClick={() => setShowForm(!showForm)} aria-expanded={showForm} aria-controls="form-medico"
                    className="inline-flex min-h-11 items-center rounded-full bg-indigo-700 px-5 font-bold text-white hover:bg-indigo-800">
                    {showForm ? "Cancelar" : "Añadir médico"}
                </button>
            </div>

            {showForm && (
                <div id="form-medico" className="mt-6 rounded-2xl border border-slate-200 bg-white p-5">
                    <DoctorForm onSaved={() => setShowForm(false)} />
                </div>
            )}

            {deleteMut.isError && (
                <p role="alert" className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4 font-medium text-red-800">
                    {apiErrorMessage(deleteMut.error, "No se pudo eliminar el médico.")}
                </p>
            )}

            {isLoading ? (
                <p className="mt-6 text-slate-600">Cargando médicos…</p>
            ) : doctors.length === 0 ? (
                <p className="mt-6 text-slate-600">Todavía no hay médicos. Añade el primero para abrir la agenda.</p>
            ) : (
                <ul className="mt-6 space-y-4">
                    {doctors.map((doc) => {
                        const open = openPanel?.id === doc.id && openPanel.panel === "horario";
                        const editing = openPanel?.id === doc.id && openPanel.panel === "datos";
                        return (
                            <li key={doc.id} className="rounded-2xl border border-slate-200 bg-white p-5">
                                <div className="flex flex-wrap items-center gap-4">
                                    <span aria-hidden="true" className="flex h-12 w-12 items-center justify-center rounded-full bg-indigo-50 text-lg font-extrabold text-indigo-700">
                                        {doc.name.replace(/^Dra?\.\s*/, "").charAt(0)}
                                    </span>
                                    <div className="min-w-0 flex-1">
                                        <h2 className="text-lg font-bold text-slate-900">{doc.name}</h2>
                                        <p className="text-slate-600">{doc.specialty || "Sin especialidad"}</p>
                                    </div>
                                    <button type="button" onClick={() => setOpenPanel(editing ? null : { id: doc.id, panel: "datos" })}
                                        aria-expanded={editing} aria-controls={`datos-${doc.id}`}
                                        className="inline-flex min-h-11 items-center rounded-full border border-slate-300 px-5 font-bold text-slate-800 hover:bg-slate-100">
                                        {editing ? "Cerrar datos" : "Editar datos"}
                                    </button>
                                    <button type="button" onClick={() => setOpenPanel(open ? null : { id: doc.id, panel: "horario" })}
                                        aria-expanded={open} aria-controls={`horario-${doc.id}`}
                                        className="inline-flex min-h-11 items-center rounded-full border border-slate-300 px-5 font-bold text-slate-800 hover:bg-slate-100">
                                        {open ? "Cerrar horario" : "Editar horario"}
                                    </button>
                                    <button type="button" aria-label={`Eliminar a ${doc.name}`}
                                        onClick={() => { if (confirm(`¿Eliminar a ${doc.name}? Sus citas pasadas se conservan sin médico.`)) deleteMut.mutate(doc.id); }}
                                        className="inline-flex min-h-11 items-center px-3 font-bold text-red-700 hover:text-red-800">
                                        Eliminar
                                    </button>
                                </div>
                                {editing && (
                                    <div id={`datos-${doc.id}`} className="mt-5 border-t border-slate-200 pt-5">
                                        <DoctorForm doctor={doc} onSaved={() => setOpenPanel(null)} />
                                    </div>
                                )}
                                {open && (
                                    <div id={`horario-${doc.id}`} className="mt-5 border-t border-slate-200 pt-5">
                                        <ScheduleEditor doctorId={doc.id} doctorName={doc.name} />
                                    </div>
                                )}
                            </li>
                        );
                    })}
                </ul>
            )}

            {doctors.length > 0 && <ScheduleBlocks doctors={doctors} />}
        </div>
    );
}

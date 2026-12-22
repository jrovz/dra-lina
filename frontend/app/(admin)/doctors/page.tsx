"use client";

import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { fetchAdminDoctors, createDoctor, deleteDoctor, apiErrorMessage } from "@/lib/api";
import ScheduleBlocks from "@/components/admin/ScheduleBlocks";
import ScheduleEditor from "@/components/admin/ScheduleEditor";

const EMPTY = { name: "", username: "", password: "", specialty: "", color: "#6366f1", bio: "" };

const FORM_FIELDS = [
    { field: "name", label: "Nombre", type: "text", autoComplete: "off" },
    { field: "specialty", label: "Especialidad", type: "text", autoComplete: "off" },
    { field: "username", label: "Usuario de acceso", type: "text", autoComplete: "off" },
    { field: "password", label: "Contraseña inicial", type: "password", autoComplete: "new-password" },
] as const;

export default function DoctorsPage() {
    const [showForm, setShowForm] = useState(false);
    const [form, setForm] = useState(EMPTY);
    const [openSchedule, setOpenSchedule] = useState<number | null>(null);
    const queryClient = useQueryClient();

    const { data, isLoading } = useQuery({ queryKey: ["admin-doctors"], queryFn: fetchAdminDoctors });
    const doctors = data?.data || [];

    const createMut = useMutation({
        mutationFn: () => createDoctor(form),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ["admin-doctors"] });
            setShowForm(false);
            setForm(EMPTY);
        },
    });

    const deleteMut = useMutation({
        mutationFn: deleteDoctor,
        onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin-doctors"] }),
    });

    const input = "w-full min-h-11 rounded-xl border border-slate-300 bg-white px-3 text-slate-900 focus:border-indigo-600";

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
                <form id="form-medico" onSubmit={(e) => { e.preventDefault(); createMut.mutate(); }}
                    className="mt-6 grid gap-4 rounded-2xl border border-slate-200 bg-white p-5 sm:grid-cols-2">
                    {FORM_FIELDS.map(({ field, label, type, autoComplete }) => (
                        <div key={field}>
                            <label htmlFor={`medico-${field}`} className="mb-1 block font-bold text-slate-700">{label}</label>
                            <input id={`medico-${field}`} type={type} required autoComplete={autoComplete}
                                minLength={field === "password" ? 12 : undefined}
                                value={form[field]} onChange={(e) => setForm({ ...form, [field]: e.target.value })}
                                className={input} />
                        </div>
                    ))}
                    <div className="sm:col-span-2">
                        <label htmlFor="medico-bio" className="mb-1 block font-bold text-slate-700">Presentación</label>
                        <textarea id="medico-bio" rows={3} value={form.bio}
                            onChange={(e) => setForm({ ...form, bio: e.target.value })}
                            className={`${input} py-2`} />
                    </div>
                    {createMut.isError && (
                        <p role="alert" className="sm:col-span-2 font-medium text-red-700">
                            {apiErrorMessage(createMut.error, "No se pudo crear el médico.")}
                        </p>
                    )}
                    <div className="sm:col-span-2">
                        <button type="submit" disabled={createMut.isPending}
                            className="inline-flex min-h-11 items-center rounded-full bg-indigo-700 px-6 font-bold text-white hover:bg-indigo-800 disabled:opacity-60">
                            {createMut.isPending ? "Creando…" : "Crear médico"}
                        </button>
                    </div>
                </form>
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
                        const open = openSchedule === doc.id;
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
                                    <button type="button" onClick={() => setOpenSchedule(open ? null : doc.id)}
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

"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { createDoctor, updateDoctor, apiErrorMessage } from "@/lib/api";
import type { Doctor } from "@/lib/types";

const FIELDS = [
    { field: "name", label: "Nombre", maxLength: 100 },
    { field: "specialty", label: "Especialidad", maxLength: 100 },
    { field: "username", label: "Usuario de acceso", maxLength: 80 },
] as const;

const INPUT = "w-full min-h-11 rounded-xl border border-slate-300 bg-white px-3 text-slate-900 focus:border-indigo-600";

/** Datos de un médico: con `doctor` lo edita; sin él, crea uno nuevo. */
export default function DoctorForm({ doctor, onSaved }: { doctor?: Doctor; onSaved: () => void }) {
    const [form, setForm] = useState({
        name: doctor?.name ?? "",
        specialty: doctor?.specialty ?? "",
        username: doctor?.username ?? "",
        password: "",
        bio: doctor?.bio ?? "",
    });
    const queryClient = useQueryClient();
    const id = `medico-${doctor?.id ?? "nuevo"}`;

    const saveMut = useMutation({
        mutationFn: () => doctor
            ? updateDoctor(doctor.id, { ...form, password: form.password || undefined })
            : createDoctor({ ...form, color: "#6366f1" }),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ["admin-doctors"] });
            // Los bloqueos muestran el nombre del médico
            queryClient.invalidateQueries({ queryKey: ["schedule-blocks"] });
            onSaved();
        },
    });

    return (
        <form onSubmit={(e) => { e.preventDefault(); saveMut.mutate(); }} className="grid gap-4 sm:grid-cols-2">
            {FIELDS.map(({ field, label, maxLength }) => (
                <div key={field}>
                    <label htmlFor={`${id}-${field}`} className="mb-1 block font-bold text-slate-700">{label}</label>
                    <input id={`${id}-${field}`} type="text" required autoComplete="off" maxLength={maxLength}
                        value={form[field]} onChange={(e) => setForm({ ...form, [field]: e.target.value })}
                        className={INPUT} />
                </div>
            ))}
            <div>
                <label htmlFor={`${id}-password`} className="mb-1 block font-bold text-slate-700">
                    {doctor ? "Nueva contraseña (opcional)" : "Contraseña inicial"}
                </label>
                <input id={`${id}-password`} type="password" required={!doctor} minLength={12} autoComplete="new-password"
                    aria-describedby={`${id}-password-ayuda`}
                    value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })}
                    className={INPUT} />
                <p id={`${id}-password-ayuda`} className="mt-1 text-sm text-slate-600">
                    Mínimo 12 caracteres.{doctor && " Déjala vacía para no cambiarla."}
                </p>
            </div>
            <div className="sm:col-span-2">
                <label htmlFor={`${id}-bio`} className="mb-1 block font-bold text-slate-700">Presentación</label>
                <textarea id={`${id}-bio`} rows={3} value={form.bio}
                    onChange={(e) => setForm({ ...form, bio: e.target.value })}
                    className={`${INPUT} py-2`} />
            </div>
            {saveMut.isError && (
                <p role="alert" className="sm:col-span-2 font-medium text-red-700">
                    {apiErrorMessage(saveMut.error, doctor ? "No se pudieron guardar los cambios." : "No se pudo crear el médico.")}
                </p>
            )}
            <div className="sm:col-span-2">
                <button type="submit" disabled={saveMut.isPending}
                    className="inline-flex min-h-11 items-center rounded-full bg-indigo-700 px-6 font-bold text-white hover:bg-indigo-800 disabled:opacity-60">
                    {doctor
                        ? (saveMut.isPending ? "Guardando…" : "Guardar cambios")
                        : (saveMut.isPending ? "Creando…" : "Crear médico")}
                </button>
            </div>
        </form>
    );
}

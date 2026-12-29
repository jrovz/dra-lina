"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ApiError, apiErrorMessage, markSicme } from "@/lib/api";
import { formatLongDate, formatTime } from "@/lib/format";
import type { Appointment, SicmeAction } from "@/lib/types";

export const SICME_LABELS: Record<SicmeAction, string> = {
    registrar: "Falta en SICME",
    mover: "Mover en SICME",
    cancelar: "Cancelar en SICME",
};

const TITLES: Record<SicmeAction, string> = {
    registrar: "Registrar en SICME la cita de",
    mover: "Mover en SICME la cita de",
    cancelar: "Cancelar en SICME la cita de",
};

const DONE: Record<SicmeAction, string> = {
    registrar: "Ya la registré en SICME",
    mover: "Ya la moví en SICME",
    cancelar: "Ya la cancelé en SICME",
};

const when = (iso: string) => `${formatLongDate(iso.slice(0, 10))}, ${formatTime(iso.slice(11, 16))}`;
const shortDate = (iso: string) => iso.slice(0, 10).split("-").reverse().join("/");

function CopyRow({ label, value }: { label: string; value?: string | null }) {
    const [state, setState] = useState<"" | "ok" | "error">("");
    async function copy() {
        try {
            await navigator.clipboard.writeText(value!);
            setState("ok");
        } catch {
            setState("error");
        }
    }
    return (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2">
            <dt className="w-44 text-slate-600">{label}</dt>
            <dd className="flex flex-1 flex-wrap items-center gap-3">
                <span className={value ? "font-bold text-slate-900" : "text-slate-600"}>{value || "No lo dio"}</span>
                {value && (
                    <button type="button" onClick={copy} aria-label={`Copiar ${label.toLowerCase()}`}
                        className="min-h-10 rounded-lg px-3 text-sm font-bold text-indigo-700 hover:bg-indigo-50">Copiar</button>
                )}
                <span role="status" className="text-sm text-slate-700">
                    {state === "ok" ? "Copiado" : state === "error" ? "No se pudo copiar. Selecciona el texto." : ""}
                </span>
            </dd>
        </div>
    );
}

/** Datos de una cita en el orden en que los pide SICME (Agenda → Asignación de Citas). */
export default function SicmeForm({ appointment, action, onClose, onDone }: {
    appointment: Appointment; action: SicmeAction; onClose: () => void; onDone: (message: string) => void;
}) {
    const queryClient = useQueryClient();
    const headingRef = useRef<HTMLHeadingElement>(null);
    useEffect(() => { headingRef.current?.focus(); }, []);

    const save = useMutation({
        mutationFn: () => markSicme(appointment),
        onSuccess: () => {
            queryClient.invalidateQueries({ queryKey: ["admin-appointments"] });
            onDone(`Cita de ${appointment.patient_name}: SICME quedó al día.`);
        },
        onError: (err) => {
            if (err instanceof ApiError && err.status === 409) queryClient.invalidateQueries({ queryKey: ["admin-appointments"] });
        },
    });
    const stale = save.error instanceof ApiError && save.error.status === 409;
    const title = `sicme-${appointment.id}`;

    return (
        <section aria-labelledby={title} className="mt-6 rounded-2xl border border-indigo-200 bg-white p-5">
            <h2 id={title} ref={headingRef} tabIndex={-1} className="text-lg font-bold text-slate-900 focus:outline-none">
                {TITLES[action]} {appointment.patient_name}
            </h2>
            <p className="mt-1 text-slate-600">
                {action === "registrar" && "En SICME abre Agenda → Asignación de Citas. Busca al paciente por su documento y, si no existe, créalo con estos datos."}
                {action === "mover" && `En SICME está el ${when(appointment.sicme_start_time!)}. Cámbiala a estos datos.`}
                {action === "cancelar" && `En SICME está el ${when(appointment.sicme_start_time!)}. Aquí ya se canceló: cancélala también allá.`}
            </p>
            {appointment.booked_name && (
                <p className="mt-3 rounded-xl bg-amber-50 p-3 text-amber-900">
                    Reservó con el nombre {appointment.booked_name}, distinto al de su ficha. Confirma quién es antes de pasarla.
                </p>
            )}
            <dl className="mt-3 divide-y divide-slate-100">
                <CopyRow label="Núm. documento" value={appointment.patient_document} />
                <CopyRow label="Nombre completo" value={appointment.patient_name} />
                {action !== "cancelar" && (
                    <>
                        {action === "registrar" && (
                            <>
                                <CopyRow label={appointment.is_minor ? "Celular del responsable" : "Celular"} value={appointment.contact_phone} />
                                <CopyRow label={appointment.is_minor ? "Correo del responsable" : "Correo"} value={appointment.contact_email} />
                                {appointment.is_minor && (
                                    <>
                                        <CopyRow label="Persona responsable" value={appointment.contact_name} />
                                        <CopyRow label="Parentesco" value={appointment.contact_relationship} />
                                        <CopyRow label="Doc. del responsable" value={appointment.contact_document} />
                                    </>
                                )}
                            </>
                        )}
                        <CopyRow label="Servicio" value={appointment.service_name} />
                        <CopyRow label="Profesional" value={appointment.doctor_name} />
                        <CopyRow label="Fecha" value={shortDate(appointment.start_time)} />
                        <CopyRow label="Hora" value={formatTime(appointment.start_time.slice(11, 16))} />
                    </>
                )}
            </dl>
            {action === "registrar" && (
                <p className="mt-3 text-slate-600">
                    La web no pide el tipo de documento{appointment.is_minor ? " del menor" : ""}, el sexo ni el contrato, y guarda nombres y apellidos juntos: confírmalos con el paciente si es nuevo en SICME.
                </p>
            )}
            {save.isError && (
                <p role="alert" className="mt-4 font-medium text-red-700">
                    {apiErrorMessage(save.error, "No se pudo guardar.")}
                </p>
            )}
            <div className="mt-5 flex flex-wrap gap-3">
                <button type="button" onClick={() => save.mutate()} disabled={save.isPending || stale}
                    className="inline-flex min-h-11 items-center rounded-full bg-indigo-700 px-6 font-bold text-white hover:bg-indigo-800 disabled:opacity-60">
                    {save.isPending ? "Guardando…" : DONE[action]}
                </button>
                <button type="button" onClick={onClose} className="min-h-11 rounded-full px-5 font-bold text-slate-700 hover:bg-slate-100">Cerrar</button>
            </div>
        </section>
    );
}

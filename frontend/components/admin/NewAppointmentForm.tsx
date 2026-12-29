"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import {
    ApiError, apiErrorMessage, createAdminAppointment, fetchAdminDoctors, fetchAdminServices, fetchAdminSlots, fetchConsentInfo,
} from "@/lib/api";
import { formatLongDate, formatTime } from "@/lib/format";
import type { StaffConsentChannel } from "@/lib/types";

type Origin = StaffConsentChannel | "sicme";

const ORIGINS: { value: Origin; label: string }[] = [
    { value: "telefono", label: "La piden por teléfono" },
    { value: "presencial", label: "La piden en el consultorio" },
    { value: "sicme", label: "Ya estaba en SICME" },
];

const EMPTY_PATIENT = { name: "", document_id: "", age: "", phone: "", email: "" };
const EMPTY_GUARDIAN = {
    full_name: "", document_type: "CC", document_number: "", relationship: "", relationship_detail: "", phone: "", email: "", accompanies: false,
};
const EMPTY_CONSENT = { general: false, sensitive: false, reminders: false };

const input = "w-full min-h-11 rounded-xl border border-slate-300 bg-white px-3 text-slate-900 focus:border-indigo-600";
const label = "mb-1 block font-bold text-slate-700";
const legend = "text-base font-bold text-slate-900";
const focusRing = "has-[:focus-visible]:outline has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-indigo-600 has-[:focus-visible]:outline-offset-2";

function Field({ id, text, type = "text", value, onChange, required = false, maxLength }: {
    id: string; text: string; type?: string; value: string; onChange: (value: string) => void; required?: boolean; maxLength?: number;
}) {
    return (
        <div>
            <label htmlFor={id} className={label}>{text}{!required && " (opcional)"}</label>
            <input id={id} type={type} value={value} required={required} maxLength={maxLength} autoComplete="off"
                min={type === "number" ? 0 : undefined} max={type === "number" ? 120 : undefined}
                className={input} onChange={(e) => onChange(e.target.value)} />
        </div>
    );
}

function Check({ text, checked, onChange, required = false }: {
    text: string; checked: boolean; onChange: (value: boolean) => void; required?: boolean;
}) {
    return (
        <label className="flex cursor-pointer items-start gap-3 text-slate-800">
            <input type="checkbox" checked={checked} required={required} className="mt-1 h-5 w-5 shrink-0 accent-indigo-700"
                onChange={(e) => onChange(e.target.checked)} />
            <span>{text}</span>
        </label>
    );
}

/** Registra una cita pedida por teléfono o en el consultorio, o copia una que ya estaba en SICME. */
export default function NewAppointmentForm({ onClose, onDone }: { onClose: () => void; onDone: (message: string) => void }) {
    const queryClient = useQueryClient();
    const [origin, setOrigin] = useState<Origin>("telefono");
    const [serviceId, setServiceId] = useState<number | null>(null);
    const [chosenDoctorId, setDoctorId] = useState<number | null>(null);
    const [date, setDate] = useState("");
    const [time, setTime] = useState("");
    const [patient, setPatient] = useState(EMPTY_PATIENT);
    const [guardian, setGuardian] = useState(EMPTY_GUARDIAN);
    const [consent, setConsent] = useState(EMPTY_CONSENT);
    const [saved, setSaved] = useState("");
    const headingRef = useRef<HTMLHeadingElement>(null);
    useEffect(() => { headingRef.current?.focus(); }, []);

    const { data: doctorsRes } = useQuery({ queryKey: ["admin-doctors"], queryFn: fetchAdminDoctors });
    const { data: servicesRes } = useQuery({ queryKey: ["admin-services"], queryFn: fetchAdminServices });
    const consentQuery = useQuery({ queryKey: ["consent-info"], queryFn: fetchConsentInfo, staleTime: 5 * 60 * 1000 });
    const consentInfo = consentQuery.data?.data;
    const doctors = doctorsRes?.data ?? [];
    const doctorId = chosenDoctorId ?? (doctors.length === 1 ? doctors[0].id : null);

    const fromSicme = origin === "sicme";
    const isMinor = patient.age !== "" && Number(patient.age) < (consentInfo?.adult_age ?? 18);

    const slotsQuery = useQuery({
        queryKey: ["admin-slots", doctorId, serviceId, date],
        queryFn: () => fetchAdminSlots(doctorId!, serviceId!, date),
        enabled: !fromSicme && !!doctorId && !!serviceId && !!date,
        staleTime: 0,
    });
    const slots = slotsQuery.data?.data ?? [];
    const closed = slotsQuery.data?.closed;
    const detail = slotsQuery.data?.closed_detail;

    const save = useMutation({
        mutationFn: () => createAdminAppointment({
            ...patient, age: Number(patient.age), is_minor: isMinor,
            service_id: serviceId!, doctor_id: doctorId!, date, time,
            ...(fromSicme ? { from_sicme: true } : {
                guardian: isMinor ? guardian : undefined,
                consent: { ...consent, policy_version: consentInfo!.policy_version, channel: origin },
            }),
        }),
        onSuccess: () => {
            for (const key of ["admin-appointments", "admin-slots", "reschedule-slots", "schedule-blocks"])
                queryClient.invalidateQueries({ queryKey: [key] });
            const what = `Cita de ${patient.name.trim()} guardada: ${formatLongDate(date)}, ${formatTime(time)}.`;
            if (!fromSicme) return onDone(`${what} Falta pasarla a SICME.`);
            // La carga inicial son muchas seguidas: el formulario queda listo para la siguiente
            setSaved(`${what} Puedes escribir la siguiente.`);
            setPatient(EMPTY_PATIENT);
            setTime("");
            headingRef.current?.focus();
        },
        onError: (err) => {
            if (!fromSicme && err instanceof ApiError && err.status === 409) {
                setTime("");
                queryClient.invalidateQueries({ queryKey: ["admin-slots"] });
            }
        },
    });

    function changeSlotFilter(apply: () => void) {
        apply();
        if (!fromSicme) setTime("");
        save.reset();
    }

    const patientField = (key: keyof typeof EMPTY_PATIENT) => ({
        id: `nueva-${key}`, value: patient[key],
        onChange: (value: string) => { setSaved(""); setPatient({ ...patient, [key]: value }); },
    });
    const guardianField = (key: Exclude<keyof typeof EMPTY_GUARDIAN, "accompanies">) => ({
        id: `nueva-responsable-${key}`, value: guardian[key],
        onChange: (value: string) => setGuardian({ ...guardian, [key]: value }),
    });

    return (
        <section aria-labelledby="nueva-cita" className="mt-6 rounded-2xl border border-indigo-200 bg-white p-5">
            <h2 id="nueva-cita" ref={headingRef} tabIndex={-1} className="text-lg font-bold text-slate-900 focus:outline-none">Nueva cita</h2>
            <p role="status" className={saved ? "mt-3 rounded-xl border border-emerald-200 bg-emerald-50 p-3 font-medium text-emerald-900" : "sr-only"}>{saved}</p>

            <form className="mt-4 space-y-6" onSubmit={(e) => { e.preventDefault(); setSaved(""); save.mutate(); }}>
                <fieldset>
                    <legend className={legend}>¿De dónde viene la cita?</legend>
                    <div className="mt-2 flex flex-wrap gap-2">
                        {ORIGINS.map((o) => (
                            <label key={o.value} className={`flex min-h-11 cursor-pointer items-center rounded-xl border px-4 font-bold ${focusRing} ${
                                origin === o.value ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-300 bg-white text-slate-800 hover:border-indigo-400"}`}>
                                <input type="radio" name="nueva-origen" value={o.value} checked={origin === o.value} className="sr-only"
                                    // Las casillas se marcan otra vez: la autorización es la que se da por ese medio
                                    onChange={() => { setOrigin(o.value); setTime(""); setConsent(EMPTY_CONSENT); save.reset(); }} />
                                {o.label}
                            </label>
                        ))}
                    </div>
                    {fromSicme && (
                        <p className="mt-2 text-slate-600">
                            Copia la hora tal como está en SICME, aunque quede fuera del horario de la web. Así esa hora deja de ofrecerse.
                            Se guarda como ya registrada en SICME y sin autorización de datos.
                        </p>
                    )}
                </fieldset>

                <fieldset>
                    <legend className={legend}>Cita</legend>
                    <div className="mt-2 grid gap-4 sm:grid-cols-2">
                        <div>
                            <label htmlFor="nueva-servicio" className={label}>Servicio</label>
                            <select id="nueva-servicio" required value={serviceId ?? ""} className={input}
                                onChange={(e) => changeSlotFilter(() => setServiceId(Number(e.target.value) || null))}>
                                <option value="">Elige un servicio</option>
                                {(servicesRes?.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                            </select>
                        </div>
                        <div>
                            <label htmlFor="nueva-medico" className={label}>Médico</label>
                            <select id="nueva-medico" required value={doctorId ?? ""} className={input}
                                onChange={(e) => changeSlotFilter(() => setDoctorId(Number(e.target.value) || null))}>
                                <option value="">Elige un médico</option>
                                {doctors.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                            </select>
                        </div>
                        <div>
                            <label htmlFor="nueva-dia" className={label}>Día</label>
                            <input id="nueva-dia" type="date" required min={format(new Date(), "yyyy-MM-dd")} value={date} className={input}
                                onChange={(e) => changeSlotFilter(() => setDate(e.target.value))} />
                        </div>
                        {fromSicme && <Field id="nueva-hora-sicme" text="Hora en SICME" type="time" required value={time} onChange={setTime} />}
                    </div>
                    {!fromSicme && doctorId && serviceId && date && (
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
                                                <label key={slot} className={`flex min-h-11 cursor-pointer items-center rounded-xl border px-4 font-bold ${focusRing} ${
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
                </fieldset>

                <fieldset>
                    <legend className={legend}>Paciente</legend>
                    <div className="mt-2 grid gap-4 sm:grid-cols-2">
                        <Field {...patientField("name")} text="Nombre completo" required maxLength={100} />
                        <Field {...patientField("document_id")} text="Número de documento" required maxLength={30} />
                        <Field {...patientField("age")} text="Edad en años" type="number" required />
                        <Field {...patientField("phone")} text="Celular" type="tel" required={!fromSicme && !isMinor} maxLength={20} />
                        <Field {...patientField("email")} text="Correo" type="email" maxLength={120} />
                    </div>
                </fieldset>

                {isMinor && !fromSicme && (
                    <fieldset className="rounded-xl border border-amber-200 bg-amber-50/50 p-4">
                        <legend className={`${legend} px-1`}>Responsable legal del menor</legend>
                        <div className="grid gap-4 sm:grid-cols-2">
                            <Field {...guardianField("full_name")} text="Nombre del responsable" required maxLength={100} />
                            <div>
                                <label htmlFor="nueva-responsable-relationship" className={label}>Parentesco</label>
                                <select id="nueva-responsable-relationship" required value={guardian.relationship} className={input}
                                    onChange={(e) => setGuardian({ ...guardian, relationship: e.target.value })}>
                                    <option value="">Elige una opción</option>
                                    {(consentInfo?.relationships ?? []).map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                                </select>
                            </div>
                            {guardian.relationship === "otro_representante" && (
                                <Field {...guardianField("relationship_detail")} text="Tipo de representante legal" required maxLength={60} />
                            )}
                            <div>
                                <label htmlFor="nueva-responsable-document_type" className={label}>Tipo de documento</label>
                                <select id="nueva-responsable-document_type" required value={guardian.document_type} className={input}
                                    onChange={(e) => setGuardian({ ...guardian, document_type: e.target.value })}>
                                    {(consentInfo?.document_types ?? []).map((d) => <option key={d.value} value={d.value}>{d.label}</option>)}
                                </select>
                            </div>
                            <Field {...guardianField("document_number")} text="Documento del responsable" required maxLength={30} />
                            <Field {...guardianField("phone")} text="Celular del responsable" type="tel" required maxLength={20} />
                            <Field {...guardianField("email")} text="Correo del responsable" type="email" maxLength={120} />
                        </div>
                        <div className="mt-4">
                            <Check required checked={guardian.accompanies} onChange={(accompanies) => setGuardian({ ...guardian, accompanies })}
                                text={consentInfo?.texts.guardian_declaration ?? ""} />
                        </div>
                    </fieldset>
                )}

                {!fromSicme && (
                    <fieldset>
                        <legend className={legend}>Autorización de datos</legend>
                        <p className="mt-1 text-slate-600">
                            Lee cada texto {isMinor ? "al responsable legal" : "al paciente"} y marca solo lo que acepte. Queda registrado que la tomaste tú.
                        </p>
                        {consentInfo ? (
                            <div className="mt-3 space-y-3">
                                <Check required checked={consent.general} onChange={(general) => setConsent({ ...consent, general })} text={consentInfo.texts.general} />
                                <Check required checked={consent.sensitive} onChange={(sensitive) => setConsent({ ...consent, sensitive })} text={consentInfo.texts.sensitive} />
                                <Check checked={consent.reminders} onChange={(reminders) => setConsent({ ...consent, reminders })} text={consentInfo.texts.reminders} />
                            </div>
                        ) : (
                            <p role={consentQuery.isError ? "alert" : undefined} className="mt-3 text-slate-700">
                                {consentQuery.isError ? "No se pudieron cargar las autorizaciones. Recarga la página." : "Cargando autorizaciones…"}
                            </p>
                        )}
                    </fieldset>
                )}

                {save.isError && <p role="alert" className="font-medium text-red-700">{apiErrorMessage(save.error, "No se pudo guardar la cita.")}</p>}
                <div className="flex flex-wrap gap-3">
                    <button type="submit" disabled={!time || save.isPending || !consentInfo}
                        className="inline-flex min-h-11 items-center rounded-full bg-indigo-700 px-6 font-bold text-white hover:bg-indigo-800 disabled:opacity-60">
                        {save.isPending ? "Guardando…" : "Guardar la cita"}
                    </button>
                    <button type="button" onClick={onClose} className="min-h-11 rounded-full px-5 font-bold text-slate-700 hover:bg-slate-100">Cerrar</button>
                </div>
            </form>
        </section>
    );
}

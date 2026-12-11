"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { fetchDoctors, fetchServices, fetchDoctorSlots, createAppointment, apiErrorMessage } from "@/lib/api";
import { formatLongDate, formatPrice, formatTime } from "@/lib/format";

type Step = "service" | "doctor" | "datetime" | "data" | "confirm";

const STEPS: { key: Step; label: string }[] = [
    { key: "service", label: "Servicio" },
    { key: "doctor", label: "Médico" },
    { key: "datetime", label: "Fecha y hora" },
    { key: "data", label: "Tus datos" },
    { key: "confirm", label: "Confirmar" },
];

interface Patient {
    name: string;
    document_id: string;
    phone: string;
    email: string;
    age: string;
}

type FieldErrors = Partial<Record<keyof Patient, string>>;

const FIELDS: {
    field: keyof Patient; label: string; type: string; required: boolean;
    autoComplete?: string; inputMode?: "numeric" | "tel" | "email" | "text"; hint?: string;
}[] = [
    { field: "name", label: "Nombre completo", type: "text", required: true, autoComplete: "name" },
    { field: "document_id", label: "Número de documento", type: "text", required: true, inputMode: "numeric", hint: "Cédula, tarjeta de identidad o registro civil, sin puntos." },
    { field: "phone", label: "Celular", type: "tel", required: true, autoComplete: "tel", inputMode: "tel", hint: "Lo usamos para confirmar la cita." },
    { field: "email", label: "Correo electrónico (opcional)", type: "email", required: false, autoComplete: "email", inputMode: "email" },
    { field: "age", label: "Edad", type: "number", required: true, inputMode: "numeric", hint: "En años. Para bebés menores de un año, escribe 0." },
];

function validate(p: Patient): FieldErrors {
    const errors: FieldErrors = {};
    if (!p.name.trim()) errors.name = "Escribe el nombre completo del paciente.";
    if (!p.document_id.trim()) errors.document_id = "Escribe el número de documento.";
    if (!/^[0-9 +()-]{7,20}$/.test(p.phone.trim())) errors.phone = "Escribe un número de celular válido, por ejemplo 3001234567.";
    if (p.email.trim() && !/^\S+@\S+\.\S+$/.test(p.email.trim())) errors.email = "Revisa el correo electrónico o déjalo vacío.";
    const age = Number(p.age);
    if (p.age.trim() === "" || !Number.isInteger(age) || age < 0 || age > 120) errors.age = "Escribe una edad entre 0 y 120 años.";
    return errors;
}

const optionClass = (selected: boolean) =>
    `flex w-full cursor-pointer items-start gap-3 rounded-xl border p-4 text-left transition-colors has-[:focus-visible]:outline has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-indigo-600 has-[:focus-visible]:outline-offset-2 ${
        selected ? "border-indigo-600 bg-indigo-50" : "border-slate-300 bg-white hover:border-indigo-400"
    }`;

export default function BookingWizard() {
    const params = useSearchParams();
    // Prellenado desde la portada (?service=&doctor=&date=&time=)
    const [initial] = useState(() => {
        const service = Number(params.get("service")) || null;
        const doctor = Number(params.get("doctor")) || null;
        const date = /^\d{4}-\d{2}-\d{2}$/.test(params.get("date") ?? "") ? params.get("date")! : "";
        const time = /^\d{2}:\d{2}$/.test(params.get("time") ?? "") ? params.get("time")! : "";
        const step: Step = !service ? "service" : !doctor ? "doctor" : !date || !time ? "datetime" : "data";
        return { service, doctor, date, time, step };
    });
    const [step, setStep] = useState<Step>(initial.step);
    const [serviceId, setServiceId] = useState<number | null>(initial.service);
    const [chosenDoctorId, setDoctorId] = useState<number | null>(initial.doctor);
    const [date, setDate] = useState(initial.date);
    const [time, setTime] = useState(initial.time);
    const [patient, setPatient] = useState<Patient>({ name: "", document_id: "", phone: "", email: "", age: "" });
    const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
    const [submitError, setSubmitError] = useState("");
    const [submitting, setSubmitting] = useState(false);
    const [done, setDone] = useState(false);
    const headingRef = useRef<HTMLHeadingElement>(null);
    const firstRender = useRef(true);

    const { data: doctorsRes } = useQuery({ queryKey: ["doctors"], queryFn: fetchDoctors });
    const { data: servicesRes } = useQuery({ queryKey: ["services"], queryFn: fetchServices });
    const doctors = useMemo(() => doctorsRes?.data ?? [], [doctorsRes]);
    const services = servicesRes?.data ?? [];
    // Con un solo médico no hace falta elegir
    const doctorId = chosenDoctorId ?? (doctors.length === 1 ? doctors[0].id : null);
    const service = services.find((s) => s.id === serviceId) ?? null;
    const doctor = doctors.find((d) => d.id === doctorId) ?? null;

    const { data: slotsRes, isLoading: slotsLoading, isError: slotsError } = useQuery({
        queryKey: ["slots", doctorId, date, serviceId],
        queryFn: () => fetchDoctorSlots(doctorId!, date, serviceId!),
        enabled: !!doctorId && !!date && !!serviceId,
    });
    const slots = slotsRes?.data ?? [];

    // Al cambiar de paso, el foco va al título del paso (WCAG 2.4.3)
    useEffect(() => {
        if (firstRender.current) { firstRender.current = false; return; }
        headingRef.current?.focus();
    }, [step, done]);

    const currentIdx = STEPS.findIndex((s) => s.key === step);
    const go = (next: Step) => { setSubmitError(""); setStep(next); };

    function continueFromData() {
        const errors = validate(patient);
        setFieldErrors(errors);
        const firstInvalid = FIELDS.find(({ field }) => errors[field]);
        if (firstInvalid) document.getElementById(firstInvalid.field)?.focus();
        else go("confirm");
    }

    async function handleSubmit() {
        if (!service || !doctor) return;
        setSubmitError("");
        setSubmitting(true);
        try {
            await createAppointment({
                name: patient.name.trim(), document_id: patient.document_id.trim(),
                phone: patient.phone.trim(), age: Number(patient.age),
                email: patient.email.trim() || undefined,
                service_id: service.id, doctor_id: doctor.id, date, time,
            });
            setDone(true);
        } catch (err) {
            setSubmitError(apiErrorMessage(err, "No pudimos registrar la cita. Inténtalo de nuevo."));
        } finally {
            setSubmitting(false);
        }
    }

    const stepTitle = "text-2xl font-extrabold tracking-tight text-slate-900 focus:outline-none";
    const primaryBtn = "inline-flex items-center justify-center min-h-12 px-7 rounded-full bg-gradient-to-r from-indigo-600 to-violet-600 text-white font-bold hover:from-indigo-700 hover:to-violet-700 disabled:opacity-60 transition-colors";
    const backBtn = "inline-flex items-center justify-center min-h-12 px-5 rounded-full text-slate-700 font-bold hover:bg-slate-100 transition-colors";

    if (done) {
        return (
            <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center">
                <h2 ref={headingRef} tabIndex={-1} className={stepTitle}>Cita solicitada</h2>
                <p className="mt-3 text-slate-700">
                    {service?.name} con {doctor?.name}, el {formatLongDate(date)} a las {formatTime(time)}
                </p>
                <p className="mt-2 text-slate-600">
                    La cita queda pendiente hasta que el consultorio la confirme al {patient.phone}.
                </p>
                <Link href="/" className="mt-6 inline-flex items-center min-h-11 font-bold text-indigo-700 underline-offset-4 hover:underline">
                    Volver al inicio
                </Link>
            </div>
        );
    }

    return (
        <div>
            {/* Indicador de pasos */}
            <ol className="mb-8 grid grid-cols-5 gap-2" aria-label="Pasos de la reserva">
                {STEPS.map((s, i) => {
                    const state = i < currentIdx ? "done" : i === currentIdx ? "current" : "todo";
                    return (
                        <li key={s.key} aria-current={state === "current" ? "step" : undefined} className="flex flex-col gap-2">
                            <span aria-hidden="true" className={`h-1.5 rounded-full ${state === "todo" ? "bg-slate-200" : "bg-indigo-600"}`} />
                            <span className={`text-xs sm:text-sm ${state === "current" ? "font-bold text-indigo-700" : "text-slate-600"}`}>
                                <span className="sr-only">Paso {i + 1} de {STEPS.length}: </span>{s.label}
                                {state === "done" && <span className="sr-only"> (completado)</span>}
                            </span>
                        </li>
                    );
                })}
            </ol>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-8">
                {step === "service" && (
                    <fieldset>
                        <legend className="contents"><h2 ref={headingRef} tabIndex={-1} className={stepTitle}>¿Qué servicio necesitas?</h2></legend>
                        <div className="mt-5 grid gap-3">
                            {services.map((svc) => (
                                <label key={svc.id} className={optionClass(serviceId === svc.id)}>
                                    <input type="radio" name="service" className="mt-1.5 h-4 w-4 accent-indigo-600"
                                        checked={serviceId === svc.id}
                                        onChange={() => { setServiceId(svc.id); setTime(""); }} />
                                    <span>
                                        <span className="block font-bold text-slate-900">{svc.name}</span>
                                        <span className="block text-slate-600">{svc.duration_minutes} minutos — {formatPrice(svc.price)}</span>
                                    </span>
                                </label>
                            ))}
                        </div>
                        <div className="mt-8 flex justify-end">
                            <button type="button" className={primaryBtn} disabled={!serviceId} onClick={() => go("doctor")}>Continuar</button>
                        </div>
                    </fieldset>
                )}

                {step === "doctor" && (
                    <fieldset>
                        <legend className="contents"><h2 ref={headingRef} tabIndex={-1} className={stepTitle}>¿Con quién quieres la cita?</h2></legend>
                        <div className="mt-5 grid gap-3 sm:grid-cols-2">
                            {doctors.map((doc) => (
                                <label key={doc.id} className={optionClass(doctorId === doc.id)}>
                                    <input type="radio" name="doctor" className="mt-1.5 h-4 w-4 accent-indigo-600"
                                        checked={doctorId === doc.id}
                                        onChange={() => { setDoctorId(doc.id); setTime(""); }} />
                                    <span>
                                        <span className="block font-bold text-slate-900">{doc.name}</span>
                                        <span className="block text-slate-600">{doc.specialty}</span>
                                    </span>
                                </label>
                            ))}
                        </div>
                        <div className="mt-8 flex justify-between gap-3">
                            <button type="button" className={backBtn} onClick={() => go("service")}>Atrás</button>
                            <button type="button" className={primaryBtn} disabled={!doctorId} onClick={() => go("datetime")}>Continuar</button>
                        </div>
                    </fieldset>
                )}

                {step === "datetime" && (
                    <div>
                        <h2 ref={headingRef} tabIndex={-1} className={stepTitle}>Elige el día y la hora</h2>
                        <div className="mt-5">
                            <label htmlFor="fecha" className="block font-bold text-slate-900">Día</label>
                            <input id="fecha" type="date" value={date} min={format(new Date(), "yyyy-MM-dd")}
                                onChange={(e) => { setDate(e.target.value); setTime(""); }}
                                className="mt-2 w-full sm:w-64 min-h-12 rounded-xl border border-slate-300 px-4 text-slate-900 focus:border-indigo-600" />
                        </div>

                        {date && (
                            <fieldset className="mt-6">
                                <legend className="font-bold text-slate-900">Horas libres el {formatLongDate(date)}</legend>
                                <div aria-live="polite">
                                    {slotsLoading ? (
                                        <p className="mt-3 text-slate-600">Consultando la agenda…</p>
                                    ) : slotsError ? (
                                        <p className="mt-3 text-red-700">No pudimos consultar la agenda. Inténtalo de nuevo en un momento.</p>
                                    ) : slots.length > 0 ? (
                                        <div className="mt-3 grid grid-cols-2 gap-2 min-[420px]:grid-cols-3 sm:grid-cols-4">
                                            {slots.map((slot) => (
                                                <label key={slot} className={`flex min-h-12 cursor-pointer items-center justify-center rounded-xl border font-bold transition-colors has-[:focus-visible]:outline has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-indigo-600 has-[:focus-visible]:outline-offset-2 ${
                                                    time === slot ? "border-indigo-600 bg-indigo-600 text-white" : "border-slate-300 bg-white text-slate-800 hover:border-indigo-400"
                                                }`}>
                                                    <input type="radio" name="hora" value={slot} className="sr-only"
                                                        checked={time === slot} onChange={() => setTime(slot)} />
                                                    {formatTime(slot)}
                                                </label>
                                            ))}
                                        </div>
                                    ) : (
                                        <p className="mt-3 text-slate-700">No hay horas libres ese día. Prueba con otra fecha.</p>
                                    )}
                                </div>
                            </fieldset>
                        )}

                        <div className="mt-8 flex justify-between gap-3">
                            <button type="button" className={backBtn} onClick={() => go("doctor")}>Atrás</button>
                            <button type="button" className={primaryBtn} disabled={!time} onClick={() => go("data")}>Continuar</button>
                        </div>
                    </div>
                )}

                {step === "data" && (
                    <form noValidate onSubmit={(e) => { e.preventDefault(); continueFromData(); }}>
                        <h2 ref={headingRef} tabIndex={-1} className={stepTitle}>Datos del paciente</h2>
                        <p className="mt-2 text-slate-600">Todos los campos son obligatorios, salvo el correo.</p>
                        <div className="mt-5 space-y-5">
                            {FIELDS.map(({ field, label, type, required, autoComplete, inputMode, hint }) => {
                                const err = fieldErrors[field];
                                const describedBy = [hint && `${field}-ayuda`, err && `${field}-error`].filter(Boolean).join(" ") || undefined;
                                return (
                                    <div key={field}>
                                        <label htmlFor={field} className="block font-bold text-slate-900">{label}</label>
                                        {hint && <p id={`${field}-ayuda`} className="text-sm text-slate-600">{hint}</p>}
                                        <input id={field} name={field} type={type} required={required}
                                            autoComplete={autoComplete} inputMode={inputMode}
                                            min={type === "number" ? 0 : undefined} max={type === "number" ? 120 : undefined}
                                            aria-invalid={!!err} aria-describedby={describedBy}
                                            value={patient[field]}
                                            onChange={(e) => setPatient({ ...patient, [field]: e.target.value })}
                                            className={`mt-2 w-full min-h-12 rounded-xl border px-4 text-slate-900 ${err ? "border-red-600" : "border-slate-300 focus:border-indigo-600"}`} />
                                        {err && <p id={`${field}-error`} className="mt-1 text-sm font-medium text-red-700">{err}</p>}
                                    </div>
                                );
                            })}
                        </div>
                        <div className="mt-8 flex justify-between gap-3">
                            <button type="button" className={backBtn} onClick={() => go("datetime")}>Atrás</button>
                            <button type="submit" className={primaryBtn}>Revisar la cita</button>
                        </div>
                    </form>
                )}

                {step === "confirm" && (
                    <div>
                        <h2 ref={headingRef} tabIndex={-1} className={stepTitle}>Revisa y confirma</h2>
                        <dl className="mt-5 divide-y divide-slate-200 rounded-xl border border-slate-200">
                            {[
                                ["Servicio", service?.name],
                                ["Médico", doctor?.name],
                                ["Día", date && formatLongDate(date)],
                                ["Hora", time && formatTime(time)],
                                ["Paciente", patient.name],
                                ["Documento", patient.document_id],
                                ["Celular", patient.phone],
                            ].map(([k, v]) => (
                                <div key={k} className="flex flex-col gap-0.5 px-4 py-3 sm:flex-row sm:justify-between">
                                    <dt className="text-slate-600">{k}</dt>
                                    <dd className="font-bold text-slate-900 first-letter:uppercase">{v}</dd>
                                </div>
                            ))}
                        </dl>
                        {submitError && (
                            <p role="alert" className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4 font-medium text-red-800">
                                {submitError}
                            </p>
                        )}
                        <div className="mt-8 flex flex-col-reverse gap-3 sm:flex-row sm:justify-between">
                            <button type="button" className={backBtn} onClick={() => go("data")}>Atrás</button>
                            <button type="button" className={primaryBtn} onClick={handleSubmit} disabled={submitting}>
                                {submitting ? "Enviando…" : "Confirmar cita"}
                            </button>
                        </div>
                    </div>
                )}
            </div>
        </div>
    );
}

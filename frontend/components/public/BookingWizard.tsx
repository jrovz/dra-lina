"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { fetchDoctors, fetchServices, fetchDoctorSlots, fetchConsentInfo, createAppointment, apiErrorMessage, ApiError } from "@/lib/api";
import { formatLongDate, formatPrice, formatTime } from "@/lib/format";
import PrivacyNotice from "./PrivacyNotice";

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

/** Para quién es la cita: señal explícita de menor de edad (Ley 1581, art. 7). */
type ForWhom = "" | "self" | "minor";

interface Guardian {
    full_name: string;
    document_type: string;
    document_number: string;
    relationship: string;
    relationship_detail: string;
    phone: string;
    email: string;
    accompanies: boolean;
}

interface Consent {
    general: boolean;
    sensitive: boolean;
    reminders: boolean;
}

/** Errores por id de campo (los ids son también los del DOM, para mover el foco). */
type FieldErrors = Record<string, string>;

const PHONE_RE = /^[0-9 +()-]{7,20}$/;
const EMAIL_RE = /^\S+@\S+\.\S+$/;
const DOCUMENT_RE = /^[A-Za-z0-9-]{3,30}$/;

const EMPTY_GUARDIAN: Guardian = {
    full_name: "", document_type: "CC", document_number: "", relationship: "",
    relationship_detail: "", phone: "", email: "", accompanies: false,
};

type PatientField = {
    field: keyof Patient; label: string; type: string; required: boolean;
    autoComplete?: string; inputMode?: "numeric" | "tel" | "email" | "text"; hint?: string;
};

/** Campos del paciente: los textos cambian si la cita es para un menor. */
function patientFields(minor: boolean): PatientField[] {
    return [
        { field: "name", label: minor ? "Nombre completo del menor" : "Nombre completo", type: "text", required: true, autoComplete: minor ? "off" : "name" },
        { field: "document_id", label: minor ? "Documento del menor" : "Número de documento", type: "text", required: true, inputMode: "numeric",
          hint: minor ? "Tarjeta de identidad o registro civil, sin puntos." : "Cédula o documento de identidad, sin puntos." },
        minor
            ? { field: "phone", label: "Celular del menor (opcional)", type: "tel", required: false, autoComplete: "off", inputMode: "tel", hint: "Confirmaremos la cita con el responsable legal." }
            : { field: "phone", label: "Celular", type: "tel", required: true, autoComplete: "tel", inputMode: "tel", hint: "Lo usamos para confirmar la cita." },
        { field: "email", label: minor ? "Correo del menor (opcional)" : "Correo electrónico (opcional)", type: "email", required: false, autoComplete: minor ? "off" : "email", inputMode: "email" },
        { field: "age", label: minor ? "Edad del menor" : "Edad", type: "number", required: true, inputMode: "numeric",
          hint: minor ? "En años. Para bebés menores de un año, escribe 0." : "En años." },
    ];
}

/** Orden de los campos en pantalla: el primero con error recibe el foco. */
const FIELD_ORDER = [
    "para_quien", "name", "document_id", "phone", "email", "age",
    "g_full_name", "g_document_type", "g_document_number", "g_relationship", "g_relationship_detail",
    "g_phone", "g_email", "g_accompanies", "c_general", "c_sensitive",
];

/** La edad contradice la opción elegida: se avisa y el usuario decide (nunca se cambia sola). */
function ageMismatch(forWhom: ForWhom, age: string, adultAge: number): "" | "self-but-minor" | "minor-but-adult" {
    const n = Number(age);
    if (age.trim() === "" || !Number.isInteger(n) || n < 0 || n > 120) return "";
    if (forWhom === "self" && n < adultAge) return "self-but-minor";
    if (forWhom === "minor" && n >= adultAge) return "minor-but-adult";
    return "";
}

function validate(forWhom: ForWhom, p: Patient, g: Guardian, c: Consent, adultAge: number): FieldErrors {
    const errors: FieldErrors = {};
    if (!forWhom) {
        errors.para_quien = "Elige para quién es la cita.";
        return errors;
    }
    const minor = forWhom === "minor";
    if (!p.name.trim()) errors.name = minor ? "Escribe el nombre completo del menor." : "Escribe el nombre completo del paciente.";
    if (!p.document_id.trim()) errors.document_id = "Escribe el número de documento.";
    if (minor ? p.phone.trim() && !PHONE_RE.test(p.phone.trim()) : !PHONE_RE.test(p.phone.trim()))
        errors.phone = minor ? "Revisa el celular del menor o déjalo vacío." : "Escribe un número de celular válido, por ejemplo 3001234567.";
    if (p.email.trim() && !EMAIL_RE.test(p.email.trim())) errors.email = "Revisa el correo electrónico o déjalo vacío.";
    const age = Number(p.age);
    if (p.age.trim() === "" || !Number.isInteger(age) || age < 0 || age > 120) errors.age = "Escribe una edad entre 0 y 120 años.";
    else if (ageMismatch(forWhom, p.age, adultAge) === "self-but-minor")
        errors.age = `Con ${age} años el paciente es menor de edad. Cambia la opción a «Para un menor de edad que acompaño».`;
    else if (ageMismatch(forWhom, p.age, adultAge) === "minor-but-adult")
        errors.age = `Con ${age} años el paciente ya es mayor de edad. Revisa la edad o cambia la opción a «Para mí».`;

    if (minor) {
        if (!g.full_name.trim()) errors.g_full_name = "Escribe el nombre completo del responsable legal.";
        if (!g.document_type) errors.g_document_type = "Elige el tipo de documento.";
        if (!DOCUMENT_RE.test(g.document_number.trim())) errors.g_document_number = "Escribe el número de documento sin puntos ni espacios.";
        else if (g.document_number.trim().toLowerCase() === p.document_id.trim().toLowerCase())
            errors.g_document_number = "El documento del responsable no puede ser el mismo del menor.";
        if (!g.relationship) errors.g_relationship = "Indica tu parentesco con el menor.";
        if (g.relationship === "otro_representante" && !g.relationship_detail.trim())
            errors.g_relationship_detail = "Describe qué tipo de representante legal eres.";
        if (!PHONE_RE.test(g.phone.trim())) errors.g_phone = "Escribe un número de celular válido, por ejemplo 3001234567.";
        if (g.email.trim() && !EMAIL_RE.test(g.email.trim())) errors.g_email = "Revisa el correo electrónico o déjalo vacío.";
        if (!g.accompanies) errors.g_accompanies = "Debes declarar que eres el responsable legal y que acompañarás al menor.";
    }
    if (!c.general) errors.c_general = "Necesitamos esta autorización para agendar la cita.";
    if (!c.sensitive) errors.c_sensitive = "Sin esta autorización no podemos agendar en línea. Puedes agendar por teléfono.";
    return errors;
}

const optionClass = (selected: boolean) =>
    `flex w-full cursor-pointer items-start gap-3 rounded-xl border p-4 text-left transition-colors has-[:focus-visible]:outline has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-indigo-600 has-[:focus-visible]:outline-offset-2 ${
        selected ? "border-indigo-600 bg-indigo-50" : "border-slate-300 bg-white hover:border-indigo-400"
    }`;

export default function BookingWizard() {
    const params = useSearchParams();
    const queryClient = useQueryClient();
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
    const [forWhom, setForWhom] = useState<ForWhom>("");
    const [guardian, setGuardian] = useState<Guardian>(EMPTY_GUARDIAN);
    const [consent, setConsent] = useState<Consent>({ general: false, sensitive: false, reminders: false });
    const [announcement, setAnnouncement] = useState("");
    const [fieldErrors, setFieldErrors] = useState<FieldErrors>({});
    const [submitError, setSubmitError] = useState("");
    const [submitting, setSubmitting] = useState(false);
    const [done, setDone] = useState(false);
    const headingRef = useRef<HTMLHeadingElement>(null);
    const firstRender = useRef(true);

    const { data: doctorsRes } = useQuery({ queryKey: ["doctors"], queryFn: fetchDoctors });
    const { data: servicesRes } = useQuery({ queryKey: ["services"], queryFn: fetchServices });
    const { data: consentRes, isError: consentError } = useQuery({
        queryKey: ["consent-info"], queryFn: fetchConsentInfo, staleTime: 5 * 60 * 1000,
    });
    const consentInfo = consentRes?.data ?? null;
    const adultAge = consentInfo?.adult_age ?? 18;
    const minor = forWhom === "minor";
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
    const maxDate = slotsRes?.max_date;

    // Al cambiar de paso, el foco va al título del paso (WCAG 2.4.3)
    useEffect(() => {
        if (firstRender.current) { firstRender.current = false; return; }
        headingRef.current?.focus();
    }, [step, done]);

    const currentIdx = STEPS.findIndex((s) => s.key === step);
    const go = (next: Step) => { setSubmitError(""); setStep(next); };

    function chooseForWhom(next: ForWhom) {
        setForWhom(next);
        // Los datos ya escritos del paciente se conservan al cambiar de opción
        setFieldErrors((prev) => {
            const rest = { ...prev };
            delete rest.para_quien;
            delete rest.age;
            return rest;
        });
        setAnnouncement(next === "minor"
            ? "Se agregó la sección Responsable legal que lo acompaña, después de los datos del menor."
            : "Se quitó la sección del responsable legal.");
    }

    function continueFromData() {
        const errors = validate(forWhom, patient, guardian, consent, adultAge);
        setFieldErrors(errors);
        const firstInvalid = FIELD_ORDER.find((id) => errors[id]);
        if (firstInvalid) {
            const el = document.getElementById(firstInvalid === "para_quien" ? "para_quien_self" : firstInvalid);
            el?.focus();
        } else go("confirm");
    }

    /** La agenda cambió: las horas libres guardadas en caché ya no valen. */
    function refreshAgenda() {
        queryClient.invalidateQueries({ queryKey: ["slots"] });
        queryClient.invalidateQueries({ queryKey: ["next-slot"] });
    }

    async function handleSubmit() {
        if (!service || !doctor || !consentInfo) return;
        setSubmitError("");
        setSubmitting(true);
        try {
            await createAppointment({
                name: patient.name.trim(), document_id: patient.document_id.trim(),
                phone: patient.phone.trim() || undefined, age: Number(patient.age),
                email: patient.email.trim() || undefined,
                service_id: service.id, doctor_id: doctor.id, date, time,
                is_minor: minor,
                guardian: minor ? {
                    full_name: guardian.full_name.trim(),
                    document_type: guardian.document_type,
                    document_number: guardian.document_number.trim(),
                    relationship: guardian.relationship,
                    relationship_detail: guardian.relationship === "otro_representante" ? guardian.relationship_detail.trim() : undefined,
                    phone: guardian.phone.trim(),
                    email: guardian.email.trim() || undefined,
                    accompanies: guardian.accompanies,
                } : undefined,
                consent: { policy_version: consentInfo.policy_version, ...consent },
            });
            setDone(true);
            refreshAgenda();
        } catch (err) {
            setSubmitError(apiErrorMessage(err, "No pudimos registrar la cita. Inténtalo de nuevo."));
            // 409: otra persona tomó la hora. Se vuelve a la agenda actualizada; los datos se conservan.
            if (err instanceof ApiError && err.status === 409) {
                refreshAgenda();
                setTime("");
                setStep("datetime");
            }
        } finally {
            setSubmitting(false);
        }
    }

    const stepTitle = "text-2xl font-extrabold tracking-tight text-slate-900 focus:outline-none";
    const primaryBtn = "inline-flex items-center justify-center min-h-12 px-7 rounded-full bg-gradient-to-r from-indigo-600 to-violet-600 text-white font-bold hover:from-indigo-700 hover:to-violet-700 disabled:opacity-60 transition-colors";
    const backBtn = "inline-flex items-center justify-center min-h-12 px-5 rounded-full text-slate-700 font-bold hover:bg-slate-100 transition-colors";
    const sectionTitle = "text-lg font-extrabold text-slate-900";
    const inputClass = (err?: string) =>
        `mt-2 w-full min-h-12 rounded-xl border px-4 text-slate-900 ${err ? "border-red-600" : "border-slate-300 focus:border-indigo-600"}`;

    function textField(id: string, label: string, value: string, onChange: (v: string) => void, opts: {
        type?: string; autoComplete?: string; inputMode?: "numeric" | "tel" | "email" | "text";
        hint?: string; required?: boolean; maxLength?: number;
    } = {}) {
        const { type = "text", autoComplete, inputMode, hint, required = true, maxLength } = opts;
        const err = fieldErrors[id];
        const describedBy = [hint && `${id}-ayuda`, err && `${id}-error`].filter(Boolean).join(" ") || undefined;
        return (
            <div>
                <label htmlFor={id} className="block font-bold text-slate-900">{label}</label>
                {hint && <p id={`${id}-ayuda`} className="text-sm text-slate-600">{hint}</p>}
                <input id={id} type={type} required={required} aria-required={required}
                    autoComplete={autoComplete} inputMode={inputMode} maxLength={maxLength}
                    aria-invalid={!!err} aria-describedby={describedBy}
                    value={value} onChange={(e) => onChange(e.target.value)}
                    className={inputClass(err)} />
                {err && <p id={`${id}-error`} className="mt-1 text-sm font-medium text-red-700">{err}</p>}
            </div>
        );
    }

    function checkbox(id: string, checked: boolean, onChange: (v: boolean) => void, text: string, required: boolean) {
        const err = fieldErrors[id];
        return (
            <div>
                <label htmlFor={id} className="flex cursor-pointer items-start gap-3">
                    <input id={id} type="checkbox" checked={checked} required={required} aria-required={required}
                        aria-invalid={!!err} aria-describedby={err ? `${id}-error` : undefined}
                        onChange={(e) => onChange(e.target.checked)}
                        className="mt-1 h-5 w-5 shrink-0 accent-indigo-600" />
                    <span className="text-slate-800">
                        {text}
                        {required ? <span className="text-slate-600"> (obligatoria)</span> : <span className="text-slate-600"> (opcional)</span>}
                    </span>
                </label>
                {err && <p id={`${id}-error`} className="mt-1 ml-8 text-sm font-medium text-red-700">{err}</p>}
            </div>
        );
    }

    if (done) {
        return (
            <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center">
                <h2 ref={headingRef} tabIndex={-1} className={stepTitle}>Cita solicitada</h2>
                <p className="mt-3 text-slate-700">
                    {service?.name} con {doctor?.name}, el {formatLongDate(date)} a las {formatTime(time)}
                </p>
                <p className="mt-2 text-slate-600">
                    La cita queda pendiente hasta que el consultorio la confirme al {minor ? guardian.phone : patient.phone}
                    {minor && <>, el celular de {guardian.full_name}</>}.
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
                        {submitError && (
                            <div role="alert" className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4 font-medium text-red-800">
                                <p>{submitError}</p>
                                <p className="mt-1 font-normal">Elige otra hora. Conservamos los datos que ya escribiste.</p>
                            </div>
                        )}
                        <div className="mt-5">
                            <label htmlFor="fecha" className="block font-bold text-slate-900">Día</label>
                            <input id="fecha" type="date" value={date} min={format(new Date(), "yyyy-MM-dd")} max={maxDate}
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
                                        <p className="mt-3 text-slate-700">
                                            {maxDate && date > maxDate
                                                ? `Solo se puede reservar en línea hasta el ${formatLongDate(maxDate)}.`
                                                : slotsRes?.closed === "festivo" ? `Ese día es festivo (${slotsRes.holiday}) y no hay atención. Prueba con otra fecha.`
                                                : slotsRes?.closed === "bloqueo" ? "Ese día no hay atención. Prueba con otra fecha."
                                                : "No hay horas libres ese día. Prueba con otra fecha."}
                                        </p>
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
                        <h2 ref={headingRef} tabIndex={-1} className={stepTitle}>Tus datos</h2>
                        <p className="sr-only" aria-live="polite">{announcement}</p>

                        {/* Señal explícita de menor de edad */}
                        <fieldset className="mt-5" aria-describedby={fieldErrors.para_quien ? "para_quien-error" : undefined}>
                            <legend className="font-bold text-slate-900">¿Para quién es la cita?</legend>
                            <div role="radiogroup" aria-required="true" aria-invalid={!!fieldErrors.para_quien} className="mt-3 grid gap-3 sm:grid-cols-2">
                                {([
                                    ["self", "Para mí", "Soy mayor de edad y la cita es para mí."],
                                    ["minor", "Para un menor de edad que acompaño", "Soy su padre, madre o representante legal."],
                                ] as const).map(([value, title, desc]) => (
                                    <label key={value} className={optionClass(forWhom === value)}>
                                        <input type="radio" name="para_quien" id={`para_quien_${value}`}
                                            className="mt-1.5 h-4 w-4 accent-indigo-600"
                                            checked={forWhom === value} onChange={() => chooseForWhom(value)} />
                                        <span>
                                            <span className="block font-bold text-slate-900">{title}</span>
                                            <span className="block text-slate-600">{desc}</span>
                                        </span>
                                    </label>
                                ))}
                            </div>
                            {fieldErrors.para_quien && <p id="para_quien-error" className="mt-2 text-sm font-medium text-red-700">{fieldErrors.para_quien}</p>}
                        </fieldset>

                        {forWhom && (
                            <>
                                <section aria-labelledby="titulo-paciente" className="mt-8">
                                    <h3 id="titulo-paciente" className={sectionTitle}>{minor ? "Datos del menor" : "Datos del paciente"}</h3>
                                    <p className="mt-1 text-slate-600">Todos los campos son obligatorios, salvo los marcados como opcionales.</p>
                                    <div className="mt-4 space-y-5">
                                        {patientFields(minor).map(({ field, label, type, required, autoComplete, inputMode, hint }) => {
                                            const err = fieldErrors[field];
                                            const mismatch = field === "age" && !err ? ageMismatch(forWhom, patient.age, adultAge) : "";
                                            const describedBy = [hint && `${field}-ayuda`, err && `${field}-error`, mismatch && "age-aviso"].filter(Boolean).join(" ") || undefined;
                                            return (
                                                <div key={field}>
                                                    <label htmlFor={field} className="block font-bold text-slate-900">{label}</label>
                                                    {hint && <p id={`${field}-ayuda`} className="text-sm text-slate-600">{hint}</p>}
                                                    <input id={field} name={field} type={type} required={required} aria-required={required}
                                                        autoComplete={autoComplete} inputMode={inputMode}
                                                        min={type === "number" ? 0 : undefined} max={type === "number" ? 120 : undefined}
                                                        aria-invalid={!!err} aria-describedby={describedBy}
                                                        value={patient[field]}
                                                        onChange={(e) => setPatient({ ...patient, [field]: e.target.value })}
                                                        className={inputClass(err)} />
                                                    {err && <p id={`${field}-error`} className="mt-1 text-sm font-medium text-red-700">{err}</p>}
                                                    {mismatch && (
                                                        <div id="age-aviso" className="mt-2 rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
                                                            <p>
                                                                {mismatch === "self-but-minor"
                                                                    ? `Con ${patient.age} años el paciente es menor de edad: necesitamos los datos de su responsable legal.`
                                                                    : `Con ${patient.age} años el paciente ya es mayor de edad.`}
                                                            </p>
                                                            <button type="button" onClick={() => chooseForWhom(mismatch === "self-but-minor" ? "minor" : "self")}
                                                                className="mt-2 inline-flex min-h-10 items-center rounded-full border border-amber-400 bg-white px-4 font-bold text-amber-900 hover:bg-amber-100">
                                                                {mismatch === "self-but-minor" ? "Cambiar a «Para un menor de edad»" : "Cambiar a «Para mí»"}
                                                            </button>
                                                        </div>
                                                    )}
                                                </div>
                                            );
                                        })}
                                    </div>
                                </section>

                                {minor && (
                                    <section aria-labelledby="titulo-responsable" className="mt-8 rounded-2xl border border-indigo-200 bg-indigo-50/40 p-4 sm:p-6">
                                        <h3 id="titulo-responsable" className={sectionTitle}>Responsable legal que lo acompaña</h3>
                                        <p className="mt-1 text-slate-600">
                                            Los datos de la madre, el padre o el representante legal que llevará al menor a la consulta.
                                            Confirmaremos la cita a su celular.
                                        </p>
                                        <div className="mt-4 space-y-5">
                                            {textField("g_full_name", "Nombre completo", guardian.full_name, (v) => setGuardian({ ...guardian, full_name: v }), { autoComplete: "name" })}

                                            <div className="grid gap-5 sm:grid-cols-[minmax(0,14rem)_1fr]">
                                                <div>
                                                    <label htmlFor="g_document_type" className="block font-bold text-slate-900">Tipo de documento</label>
                                                    <select id="g_document_type" value={guardian.document_type} aria-required="true"
                                                        aria-invalid={!!fieldErrors.g_document_type}
                                                        aria-describedby={fieldErrors.g_document_type ? "g_document_type-error" : undefined}
                                                        onChange={(e) => setGuardian({ ...guardian, document_type: e.target.value })}
                                                        className={`${inputClass(fieldErrors.g_document_type)} bg-white`}>
                                                        {(consentInfo?.document_types ?? [{ value: "CC", label: "Cédula de ciudadanía" }]).map(({ value, label }) => (
                                                            <option key={value} value={value}>{label}</option>
                                                        ))}
                                                    </select>
                                                    {fieldErrors.g_document_type && <p id="g_document_type-error" className="mt-1 text-sm font-medium text-red-700">{fieldErrors.g_document_type}</p>}
                                                </div>
                                                {textField("g_document_number", "Número de documento", guardian.document_number, (v) => setGuardian({ ...guardian, document_number: v }), { inputMode: "numeric", hint: "Sin puntos ni espacios." })}
                                            </div>

                                            <div>
                                                <label htmlFor="g_relationship" className="block font-bold text-slate-900">Parentesco con el menor</label>
                                                <select id="g_relationship" value={guardian.relationship} aria-required="true"
                                                    aria-invalid={!!fieldErrors.g_relationship}
                                                    aria-describedby={fieldErrors.g_relationship ? "g_relationship-error" : undefined}
                                                    onChange={(e) => setGuardian({ ...guardian, relationship: e.target.value })}
                                                    className={`${inputClass(fieldErrors.g_relationship)} bg-white`}>
                                                    <option value="">Elige una opción</option>
                                                    {(consentInfo?.relationships ?? []).map(({ value, label }) => (
                                                        <option key={value} value={value}>{label}</option>
                                                    ))}
                                                </select>
                                                {fieldErrors.g_relationship && <p id="g_relationship-error" className="mt-1 text-sm font-medium text-red-700">{fieldErrors.g_relationship}</p>}
                                            </div>

                                            {guardian.relationship === "otro_representante" &&
                                                textField("g_relationship_detail", "¿Qué tipo de representante legal eres?", guardian.relationship_detail,
                                                    (v) => setGuardian({ ...guardian, relationship_detail: v }),
                                                    { hint: "Por ejemplo: abuela con custodia, tutor designado por un juez.", maxLength: 60 })}

                                            {textField("g_phone", "Celular", guardian.phone, (v) => setGuardian({ ...guardian, phone: v }), { type: "tel", autoComplete: "tel", inputMode: "tel", hint: "Lo usamos para confirmar la cita." })}
                                            {textField("g_email", "Correo electrónico (opcional)", guardian.email, (v) => setGuardian({ ...guardian, email: v }), { type: "email", autoComplete: "email", inputMode: "email", required: false })}

                                            {checkbox("g_accompanies", guardian.accompanies, (v) => setGuardian({ ...guardian, accompanies: v }),
                                                consentInfo?.texts.guardian_declaration ?? "Declaro que soy el padre, la madre o el representante legal del menor y que lo acompañaré a la consulta.", true)}
                                        </div>
                                    </section>
                                )}

                                <section aria-labelledby="titulo-autorizacion" className="mt-8">
                                    <h3 id="titulo-autorizacion" className={sectionTitle}>Autorización de tratamiento de datos</h3>
                                    <div className="mt-3">
                                        <PrivacyNotice id="aviso-privacidad" />
                                    </div>
                                    {consentError ? (
                                        <p role="alert" className="mt-4 rounded-xl border border-red-200 bg-red-50 p-4 font-medium text-red-800">
                                            No pudimos cargar las autorizaciones. Recarga la página o agenda por teléfono.
                                        </p>
                                    ) : !consentInfo ? (
                                        <p className="mt-4 text-slate-600">Cargando autorizaciones…</p>
                                    ) : (
                                        <div className="mt-4 space-y-4">
                                            {checkbox("c_general", consent.general, (v) => setConsent({ ...consent, general: v }), consentInfo.texts.general, true)}
                                            {checkbox("c_sensitive", consent.sensitive, (v) => setConsent({ ...consent, sensitive: v }), consentInfo.texts.sensitive, true)}
                                            {checkbox("c_reminders", consent.reminders, (v) => setConsent({ ...consent, reminders: v }), consentInfo.texts.reminders, false)}
                                        </div>
                                    )}
                                </section>
                            </>
                        )}

                        <div className="mt-8 flex justify-between gap-3">
                            <button type="button" className={backBtn} onClick={() => go("datetime")}>Atrás</button>
                            <button type="submit" className={primaryBtn} disabled={!!forWhom && !consentInfo}>Revisar la cita</button>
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
                                ["Cita para", minor ? "Un menor de edad" : "Mí (mayor de edad)"],
                                [minor ? "Menor" : "Paciente", patient.name],
                                ["Documento", patient.document_id],
                                ["Edad", `${patient.age} ${patient.age === "1" ? "año" : "años"}`],
                                ...(!minor ? [["Celular", patient.phone]] : []),
                            ].map(([k, v]) => (
                                <div key={k} className="flex flex-col gap-0.5 px-4 py-3 sm:flex-row sm:justify-between">
                                    <dt className="text-slate-600">{k}</dt>
                                    <dd className="font-bold text-slate-900 first-letter:uppercase">{v}</dd>
                                </div>
                            ))}
                        </dl>

                        {minor && (
                            <>
                                <h3 className={`${sectionTitle} mt-6`}>Responsable legal</h3>
                                <dl className="mt-3 divide-y divide-slate-200 rounded-xl border border-slate-200">
                                    {[
                                        ["Nombre", guardian.full_name],
                                        ["Documento", `${guardian.document_type} ${guardian.document_number}`],
                                        ["Parentesco", guardian.relationship === "otro_representante"
                                            ? guardian.relationship_detail
                                            : consentInfo?.relationships.find((r) => r.value === guardian.relationship)?.label ?? guardian.relationship],
                                        ["Celular", guardian.phone],
                                        ...(guardian.email.trim() ? [["Correo", guardian.email]] : []),
                                        ["Acompaña al menor", "Sí"],
                                    ].map(([k, v]) => (
                                        <div key={k} className="flex flex-col gap-0.5 px-4 py-3 sm:flex-row sm:justify-between">
                                            <dt className="text-slate-600">{k}</dt>
                                            <dd className="font-bold text-slate-900">{v}</dd>
                                        </div>
                                    ))}
                                </dl>
                            </>
                        )}

                        <h3 className={`${sectionTitle} mt-6`}>Autorizaciones</h3>
                        <ul className="mt-3 space-y-1 text-slate-700">
                            <li>✓ Tratamiento de datos personales</li>
                            <li>✓ Tratamiento de datos de salud</li>
                            <li>{consent.reminders ? "✓ Recordatorios por WhatsApp o correo" : "✗ Sin recordatorios por WhatsApp o correo"}</li>
                        </ul>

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

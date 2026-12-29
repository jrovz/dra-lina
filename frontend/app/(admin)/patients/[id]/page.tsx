"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format } from "date-fns";
import { es } from "date-fns/locale";
import {
    anonymizePatient, apiErrorMessage, downloadPatientExport, fetchConsentInfo, fetchPatientFile,
    revokePatientConsent, updateGuardian, updatePatient,
} from "@/lib/api";
import { statusClass, statusLabel } from "@/lib/appointmentStatus";
import type { GuardianData, PatientData, PatientFile } from "@/lib/types";

const card = "rounded-2xl border border-slate-200 bg-white p-5 sm:p-6";
const h2 = "text-lg font-extrabold text-slate-900";
const input = "mt-1 w-full min-h-11 rounded-xl border border-slate-300 bg-white px-3 text-slate-900 focus:border-indigo-600";
const label = "block text-sm font-bold text-slate-800";
const primaryBtn = "inline-flex min-h-11 items-center rounded-xl bg-indigo-700 px-5 font-bold text-white hover:bg-indigo-800 disabled:opacity-60";
const secondaryBtn = "inline-flex min-h-11 items-center rounded-xl border border-slate-300 bg-white px-4 font-bold text-slate-800 hover:bg-slate-50 disabled:opacity-60";

function fmt(value: string | null, pattern = "d MMM yyyy, h:mm a") {
    return value ? format(new Date(value), pattern, { locale: es }) : "—";
}

export default function PatientFilePage() {
    const params = useParams<{ id: string }>();
    const id = Number(params.id);
    const queryClient = useQueryClient();
    const [notice, setNotice] = useState("");
    const [error, setError] = useState("");

    const { data, isLoading, isError } = useQuery({
        queryKey: ["patient-file", id],
        queryFn: () => fetchPatientFile(id),
        enabled: Number.isInteger(id) && id > 0,
    });
    const file = data?.data;

    /** Tras cada acción, la ficha se reemplaza con la respuesta del servidor. */
    function applyFile(next: PatientFile, message: string) {
        queryClient.setQueryData(["patient-file", id], { data: next });
        queryClient.invalidateQueries({ queryKey: ["admin-patients"] });
        queryClient.invalidateQueries({ queryKey: ["admin-appointments"] });
        setError("");
        setNotice(message);
    }
    function fail(err: unknown) {
        setNotice("");
        setError(apiErrorMessage(err));
    }

    if (isLoading) return <p className="text-slate-600">Cargando la ficha del paciente…</p>;
    if (isError || !file) {
        return (
            <div>
                <p className="text-red-700">No encontramos este paciente.</p>
                <Link href="/patients" className="mt-3 inline-block font-bold text-indigo-700 hover:underline">Volver a pacientes</Link>
            </div>
        );
    }

    const p = file.patient;
    const suppressed = !!p.anonymized_at;
    const guardians = file.appointments
        .filter((a) => a.guardian)
        .map((a) => ({ guardian: a.guardian as GuardianData, appointment: a }));
    const activeConsents = file.consents.filter((c) => !c.revoked_at).length;

    return (
        <div className="space-y-6">
            <div>
                <Link href="/patients" className="text-sm font-bold text-indigo-700 hover:underline">← Pacientes</Link>
                <h1 className="mt-2 flex flex-wrap items-center gap-3 text-2xl font-extrabold text-slate-900">
                    {p.name}
                    {suppressed && <span className="rounded-full bg-slate-200 px-3 py-1 text-sm font-bold text-slate-700">Datos suprimidos</span>}
                </h1>
                {suppressed && (
                    <p className="mt-1 text-slate-600">
                        Los datos identificativos se suprimieron el {fmt(p.anonymized_at)}. Se conservan las citas y la
                        constancia de las autorizaciones, sin identificar al titular.
                    </p>
                )}
            </div>

            <div aria-live="polite">
                {notice && <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 font-medium text-emerald-900">{notice}</p>}
                {error && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 font-medium text-red-800">{error}</p>}
            </div>

            <PatientDataCard patient={p} disabled={suppressed}
                onSaved={(next) => applyFile(next, "Datos del paciente actualizados.")} onError={fail} />

            {guardians.length > 0 && (
                <section aria-labelledby="titulo-responsables" className={card}>
                    <h2 id="titulo-responsables" className={h2}>Responsables legales</h2>
                    <p className="mt-1 text-sm text-slate-600">Quién acompañó al menor en cada cita. También son titulares de sus datos.</p>
                    <ul className="mt-4 space-y-4">
                        {guardians.map(({ guardian, appointment }) => (
                            <GuardianItem key={guardian.id} guardian={guardian} when={fmt(appointment.start_time, "d MMM yyyy")}
                                disabled={suppressed}
                                onSaved={(next) => applyFile(next, "Datos del responsable legal actualizados.")} onError={fail} />
                        ))}
                    </ul>
                </section>
            )}

            <section aria-labelledby="titulo-citas" className={card}>
                <h2 id="titulo-citas" className={h2}>Citas</h2>
                {file.appointments.length === 0 ? (
                    <p className="mt-3 text-slate-600">Sin citas.</p>
                ) : (
                    <div className="mt-3 overflow-x-auto">
                        <table className="w-full min-w-[560px] text-sm">
                            <caption className="sr-only">Citas del paciente</caption>
                            <thead className="text-left text-slate-700">
                                <tr>
                                    <th scope="col" className="py-2 pr-4 font-bold">Fecha</th>
                                    <th scope="col" className="py-2 pr-4 font-bold">Servicio</th>
                                    <th scope="col" className="py-2 pr-4 font-bold">Médico</th>
                                    <th scope="col" className="py-2 font-bold">Estado</th>
                                </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                                {file.appointments.map((a) => (
                                    <tr key={a.id}>
                                        <td className="py-2 pr-4 text-slate-800">
                                            {fmt(a.start_time)}
                                            {a.is_minor && <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-bold text-amber-900">Menor</span>}
                                            {(a.booked_name || a.contact_phone || a.contact_email) && (
                                                <span className="block text-slate-600">
                                                    Al reservar: {[a.booked_name, a.contact_phone, a.contact_email].filter(Boolean).join(" · ")}
                                                </span>
                                            )}
                                        </td>
                                        <td className="py-2 pr-4 text-slate-700">{a.service_name ?? "—"}</td>
                                        <td className="py-2 pr-4 text-slate-700">{a.doctor_name ?? "—"}</td>
                                        <td className="py-2">
                                            <span className={`rounded-full px-2 py-0.5 text-xs font-bold ${statusClass(a.status)}`}>{statusLabel(a.status)}</span>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </section>

            <section aria-labelledby="titulo-autorizaciones" className={card}>
                <h2 id="titulo-autorizaciones" className={h2}>Autorizaciones de tratamiento de datos</h2>
                {file.consents.length === 0 ? (
                    <p className="mt-3 text-slate-600">
                        No hay autorizaciones registradas (citas creadas antes de que existiera el registro, o traídas de SICME).
                    </p>
                ) : (
                    <ul className="mt-3 space-y-3">
                        {file.consents.map((c) => (
                            <li key={c.id} className="rounded-xl border border-slate-200 p-4 text-sm">
                                <p className="flex flex-wrap items-center gap-2 font-bold text-slate-900">
                                    Otorgada el {fmt(c.granted_at)}
                                    {c.revoked_at
                                        ? <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs text-slate-700">Revocada el {fmt(c.revoked_at, "d MMM yyyy")}</span>
                                        : <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs text-emerald-800">Vigente</span>}
                                </p>
                                <p className="mt-1 text-slate-700">
                                    {c.granted_by === "representante" ? `Por el responsable legal${c.guardian_name ? `: ${c.guardian_name}` : ""}` : "Por el titular"}
                                    {" · "}{c.channel_label}{" · "}Política versión {c.policy_version}
                                </p>
                                <p className="mt-1 text-slate-700">
                                    Datos personales: {c.scope_general ? "sí" : "no"} · Datos de salud: {c.scope_sensitive ? "sí" : "no"} ·
                                    Recordatorios: {c.scope_reminders ? "sí" : "no"}
                                </p>
                            </li>
                        ))}
                    </ul>
                )}
            </section>

            {file.data_requests.length > 0 && (
                <section aria-labelledby="titulo-solicitudes" className={card}>
                    <h2 id="titulo-solicitudes" className={h2}>Solicitudes sobre sus datos</h2>
                    <ul className="mt-3 space-y-2 text-sm">
                        {file.data_requests.map((r) => (
                            <li key={r.id} className="flex flex-wrap items-center gap-x-3 gap-y-1">
                                <Link href={`/privacy-requests/${r.id}`} className="font-bold text-indigo-700 hover:underline">{r.radicado}</Link>
                                <span className="text-slate-800">{r.type_label}</span>
                                <span className="text-slate-600">· {r.status_label} · recibida el {fmt(r.received_at, "d MMM yyyy")}</span>
                            </li>
                        ))}
                    </ul>
                </section>
            )}

            <RightsActions patient={p} suppressed={suppressed} activeConsents={activeConsents}
                onExportError={fail}
                onExported={() => { setError(""); setNotice("Se descargó el archivo con todos los datos del paciente."); }}
                onRevoked={(next, n) => applyFile(next, n > 0 ? `Se revocaron ${n} autorización(es).` : "No había autorizaciones vigentes.")}
                onSuppressed={(next, n) => applyFile(next, `Datos suprimidos.${n > 0 ? ` Se cancelaron ${n} cita(s) futura(s).` : ""}`)}
                onError={fail} />
        </div>
    );
}

function PatientDataCard({ patient, disabled, onSaved, onError }: {
    patient: PatientData; disabled: boolean;
    onSaved: (f: PatientFile) => void; onError: (e: unknown) => void;
}) {
    const [editing, setEditing] = useState(false);
    const [form, setForm] = useState({ name: "", document_id: "", phone: "", email: "", age: "" });

    const save = useMutation({
        mutationFn: () => updatePatient(patient.id, {
            name: form.name, document_id: form.document_id, phone: form.phone,
            email: form.email, age: Number(form.age),
        }),
        onSuccess: (res) => { setEditing(false); onSaved(res.data); },
        onError,
    });

    function startEdit() {
        setForm({
            name: patient.name, document_id: patient.document_id, phone: patient.phone ?? "",
            email: patient.email ?? "", age: String(patient.age),
        });
        setEditing(true);
    }

    return (
        <section aria-labelledby="titulo-datos" className={card}>
            <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 id="titulo-datos" className={h2}>Datos del paciente</h2>
                {!editing && !disabled && <button type="button" className={secondaryBtn} onClick={startEdit}>Corregir datos</button>}
            </div>
            {editing ? (
                <form className="mt-4 grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
                    {([
                        ["p-name", "Nombre completo", "name", "text"],
                        ["p-doc", "Documento", "document_id", "text"],
                        ["p-phone", "Celular", "phone", "tel"],
                        ["p-email", "Correo", "email", "email"],
                        ["p-age", "Edad", "age", "number"],
                    ] as const).map(([inputId, text, field, type]) => (
                        <div key={field}>
                            <label htmlFor={inputId} className={label}>{text}</label>
                            <input id={inputId} type={type} value={form[field]} className={input}
                                min={type === "number" ? 0 : undefined} max={type === "number" ? 120 : undefined}
                                onChange={(e) => setForm({ ...form, [field]: e.target.value })} />
                        </div>
                    ))}
                    <div className="flex flex-wrap gap-2 sm:col-span-2">
                        <button type="submit" className={primaryBtn} disabled={save.isPending}>{save.isPending ? "Guardando…" : "Guardar"}</button>
                        <button type="button" className={secondaryBtn} onClick={() => setEditing(false)}>Cancelar</button>
                    </div>
                </form>
            ) : (
                <dl className="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
                    {[
                        ["Documento", patient.document_id],
                        ["Edad", `${patient.age} ${patient.age === 1 ? "año" : "años"}`],
                        ["Celular", patient.phone ?? "—"],
                        ["Correo", patient.email ?? "—"],
                        ["Registrado", fmt(patient.created_at, "d MMM yyyy")],
                        ["Última modificación", fmt(patient.updated_at, "d MMM yyyy")],
                    ].map(([k, v]) => (
                        <div key={k}>
                            <dt className="text-slate-600">{k}</dt>
                            <dd className="font-bold text-slate-900">{v}</dd>
                        </div>
                    ))}
                </dl>
            )}
        </section>
    );
}

function GuardianItem({ guardian, when, disabled, onSaved, onError }: {
    guardian: GuardianData; when: string; disabled: boolean;
    onSaved: (f: PatientFile) => void; onError: (e: unknown) => void;
}) {
    const [editing, setEditing] = useState(false);
    const [form, setForm] = useState(guardian);
    const { data: consentRes } = useQuery({ queryKey: ["consent-info"], queryFn: fetchConsentInfo, staleTime: 5 * 60 * 1000, enabled: editing });
    const options = consentRes?.data;
    const prefix = `g${guardian.id}`;

    const save = useMutation({
        mutationFn: () => updateGuardian(guardian.id, {
            full_name: form.full_name, document_type: form.document_type, document_number: form.document_number,
            relationship: form.relationship,
            relationship_detail: form.relationship === "otro_representante" ? form.relationship_detail ?? "" : null,
            phone: form.phone ?? "", email: form.email ?? "",
        }),
        onSuccess: (res) => { setEditing(false); onSaved(res.data); },
        onError,
    });

    return (
        <li className="rounded-xl border border-slate-200 p-4">
            {editing ? (
                <form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
                    <div className="sm:col-span-2">
                        <label htmlFor={`${prefix}-name`} className={label}>Nombre completo</label>
                        <input id={`${prefix}-name`} value={form.full_name} className={input}
                            onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
                    </div>
                    <div>
                        <label htmlFor={`${prefix}-doctype`} className={label}>Tipo de documento</label>
                        <select id={`${prefix}-doctype`} value={form.document_type} className={input}
                            onChange={(e) => setForm({ ...form, document_type: e.target.value })}>
                            {(options?.document_types ?? [{ value: form.document_type, label: form.document_type }]).map((o) => (
                                <option key={o.value} value={o.value}>{o.label}</option>
                            ))}
                        </select>
                    </div>
                    <div>
                        <label htmlFor={`${prefix}-doc`} className={label}>Número de documento</label>
                        <input id={`${prefix}-doc`} value={form.document_number} className={input}
                            onChange={(e) => setForm({ ...form, document_number: e.target.value })} />
                    </div>
                    <div>
                        <label htmlFor={`${prefix}-rel`} className={label}>Parentesco</label>
                        <select id={`${prefix}-rel`} value={form.relationship} className={input}
                            onChange={(e) => setForm({ ...form, relationship: e.target.value })}>
                            {(options?.relationships ?? [{ value: form.relationship, label: form.relationship_label ?? form.relationship }]).map((o) => (
                                <option key={o.value} value={o.value}>{o.label}</option>
                            ))}
                        </select>
                    </div>
                    {form.relationship === "otro_representante" && (
                        <div>
                            <label htmlFor={`${prefix}-detail`} className={label}>Tipo de representante</label>
                            <input id={`${prefix}-detail`} value={form.relationship_detail ?? ""} maxLength={60} className={input}
                                onChange={(e) => setForm({ ...form, relationship_detail: e.target.value })} />
                        </div>
                    )}
                    <div>
                        <label htmlFor={`${prefix}-phone`} className={label}>Celular</label>
                        <input id={`${prefix}-phone`} type="tel" value={form.phone ?? ""} className={input}
                            onChange={(e) => setForm({ ...form, phone: e.target.value })} />
                    </div>
                    <div>
                        <label htmlFor={`${prefix}-email`} className={label}>Correo (opcional)</label>
                        <input id={`${prefix}-email`} type="email" value={form.email ?? ""} className={input}
                            onChange={(e) => setForm({ ...form, email: e.target.value })} />
                    </div>
                    <div className="flex flex-wrap gap-2 sm:col-span-2">
                        <button type="submit" className={primaryBtn} disabled={save.isPending}>{save.isPending ? "Guardando…" : "Guardar"}</button>
                        <button type="button" className={secondaryBtn} onClick={() => setEditing(false)}>Cancelar</button>
                    </div>
                </form>
            ) : (
                <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="text-sm">
                        <p className="font-bold text-slate-900">{guardian.full_name}</p>
                        <p className="text-slate-700">
                            {guardian.relationship_label} · {guardian.document_type} {guardian.document_number}
                        </p>
                        <p className="text-slate-700">
                            {guardian.phone || "Sin celular"}{guardian.email ? ` · ${guardian.email}` : ""}
                        </p>
                        <p className="text-slate-600">Cita del {when}{guardian.accompanies ? " · declaró que acompaña al menor" : ""}</p>
                    </div>
                    {!disabled && (
                        <button type="button" className={secondaryBtn} onClick={() => { setForm(guardian); setEditing(true); }}>
                            Corregir
                        </button>
                    )}
                </div>
            )}
        </li>
    );
}

function RightsActions({ patient, suppressed, activeConsents, onExported, onExportError, onRevoked, onSuppressed, onError }: {
    patient: PatientData; suppressed: boolean; activeConsents: number;
    onExported: () => void; onExportError: (e: unknown) => void;
    onRevoked: (f: PatientFile, n: number) => void;
    onSuppressed: (f: PatientFile, n: number) => void;
    onError: (e: unknown) => void;
}) {
    const [panel, setPanel] = useState<"" | "revoke" | "suppress">("");
    const [confirmDoc, setConfirmDoc] = useState("");
    const [exporting, setExporting] = useState(false);

    const revoke = useMutation({
        mutationFn: () => revokePatientConsent(patient.id),
        onSuccess: (res) => { setPanel(""); onRevoked(res.data, res.data.revoked); },
        onError,
    });
    const suppress = useMutation({
        mutationFn: () => anonymizePatient(patient.id, confirmDoc.trim()),
        onSuccess: (res) => { setPanel(""); setConfirmDoc(""); onSuppressed(res.data, res.data.cancelled_appointments); },
        onError,
    });

    async function handleExport() {
        setExporting(true);
        try { await downloadPatientExport(patient.id); onExported(); }
        catch (err) { onExportError(err); }
        finally { setExporting(false); }
    }

    return (
        <section aria-labelledby="titulo-derechos" className={card}>
            <h2 id="titulo-derechos" className={h2}>Derechos del titular</h2>
            <p className="mt-1 text-sm text-slate-600">
                Úsalos cuando el paciente o su responsable legal lo soliciten, después de verificar su identidad.
            </p>

            <div className="mt-4 flex flex-wrap gap-2">
                <button type="button" className={secondaryBtn} onClick={handleExport} disabled={exporting}>
                    {exporting ? "Preparando…" : "Exportar todos sus datos"}
                </button>
                {!suppressed && (
                    <>
                        <button type="button" className={secondaryBtn} aria-expanded={panel === "revoke"} aria-controls="panel-revocar"
                            onClick={() => setPanel(panel === "revoke" ? "" : "revoke")} disabled={activeConsents === 0}>
                            Revocar autorización{activeConsents === 0 ? " (no hay vigentes)" : ""}
                        </button>
                        <button type="button" aria-expanded={panel === "suppress"} aria-controls="panel-suprimir"
                            onClick={() => setPanel(panel === "suppress" ? "" : "suppress")}
                            className="inline-flex min-h-11 items-center rounded-xl border border-red-300 bg-white px-4 font-bold text-red-800 hover:bg-red-50">
                            Suprimir datos
                        </button>
                    </>
                )}
            </div>

            {panel === "revoke" && (
                <div id="panel-revocar" className="mt-4 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">
                    <p className="font-bold">¿Revocar las {activeConsents} autorización(es) vigente(s)?</p>
                    <p className="mt-1">
                        Quedan marcadas como revocadas (no se borran: son la prueba de lo que autorizó) y se desactivan los
                        recordatorios. Si además pide que se borren sus datos, usa «Suprimir datos».
                    </p>
                    <div className="mt-3 flex flex-wrap gap-2">
                        <button type="button" className={primaryBtn} onClick={() => revoke.mutate()} disabled={revoke.isPending}>
                            {revoke.isPending ? "Revocando…" : "Sí, revocar"}
                        </button>
                        <button type="button" className={secondaryBtn} onClick={() => setPanel("")}>Cancelar</button>
                    </div>
                </div>
            )}

            {panel === "suppress" && (
                <form id="panel-suprimir" className="mt-4 rounded-xl border border-red-300 bg-red-50 p-4 text-sm text-red-950"
                    onSubmit={(e) => { e.preventDefault(); suppress.mutate(); }}>
                    <p className="font-bold">Suprimir los datos de {patient.name}</p>
                    <ul className="mt-1 list-disc space-y-1 pl-5">
                        <li>Se reemplazan su nombre, documento, celular y correo, y los de sus responsables legales.</li>
                        <li>Se cancelan sus citas futuras pendientes o confirmadas.</li>
                        <li>Las citas pasadas y la constancia de las autorizaciones se conservan sin identificarlo.</li>
                        <li><strong>No se puede deshacer.</strong> Descarga antes sus datos si necesitas entregárselos.</li>
                    </ul>
                    <label htmlFor="confirmar-supresion" className="mt-3 block font-bold">
                        Para confirmar, escribe el documento del paciente: {patient.document_id}
                    </label>
                    <input id="confirmar-supresion" value={confirmDoc} onChange={(e) => setConfirmDoc(e.target.value)}
                        autoComplete="off" className={`${input} max-w-xs`} />
                    <div className="mt-3 flex flex-wrap gap-2">
                        <button type="submit" disabled={confirmDoc.trim() !== patient.document_id || suppress.isPending}
                            className="inline-flex min-h-11 items-center rounded-xl bg-red-700 px-5 font-bold text-white hover:bg-red-800 disabled:opacity-50">
                            {suppress.isPending ? "Suprimiendo…" : "Suprimir definitivamente"}
                        </button>
                        <button type="button" className={secondaryBtn} onClick={() => { setPanel(""); setConfirmDoc(""); }}>Cancelar</button>
                    </div>
                </form>
            )}
        </section>
    );
}

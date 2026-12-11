"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { format, parseISO } from "date-fns";
import { es } from "date-fns/locale";
import { apiErrorMessage, createDataRequest, fetchDataRequestOptions } from "@/lib/api";
import type { DataRequestReceipt } from "@/lib/types";
import PrivacyNotice from "./PrivacyNotice";

/** Orden en que se revisan los campos: el primero con error recibe el foco. */
const FIELD_ORDER = ["tipo_0", "dr_name", "dr_document", "dr_on_behalf", "canal_email", "dr_contact", "dr_description", "dr_accept"];

const inputClass = (err?: string) =>
    `mt-2 w-full min-h-12 rounded-xl border px-4 text-slate-900 ${err ? "border-red-600" : "border-slate-300 focus:border-indigo-600"}`;
const legendClass = "text-lg font-extrabold text-slate-900";

export default function DataRequestForm() {
    const { data, isLoading, isError } = useQuery({ queryKey: ["data-request-options"], queryFn: fetchDataRequestOptions });
    const types = data?.data.types ?? [];

    const [type, setType] = useState("");
    const [actingAs, setActingAs] = useState<"titular" | "representante">("titular");
    const [name, setName] = useState("");
    const [documentId, setDocumentId] = useState("");
    const [onBehalfOf, setOnBehalfOf] = useState("");
    const [channel, setChannel] = useState<"email" | "phone">("email");
    const [contact, setContact] = useState("");
    const [description, setDescription] = useState("");
    const [accept, setAccept] = useState(false);
    const [errors, setErrors] = useState<Record<string, string>>({});
    const [serverError, setServerError] = useState("");
    const [sending, setSending] = useState(false);
    const [receipt, setReceipt] = useState<DataRequestReceipt | null>(null);
    const doneRef = useRef<HTMLHeadingElement>(null);

    const selected = types.find((t) => t.value === type);
    const needsDescription = !!selected?.needs_description;

    useEffect(() => { if (receipt) doneRef.current?.focus(); }, [receipt]);

    function validate() {
        const e: Record<string, string> = {};
        if (!type) e.tipo_0 = "Elige qué quieres solicitar.";
        if (name.trim().length < 3) e.dr_name = "Escribe tu nombre completo.";
        if (!/^[A-Za-z0-9-]{3,30}$/.test(documentId.trim())) e.dr_document = "Escribe tu número de documento, sin puntos ni espacios.";
        if (actingAs === "representante" && onBehalfOf.trim().length < 3) e.dr_on_behalf = "Escribe el nombre de la persona que representas.";
        if (channel === "email" && !/^\S+@\S+\.\S+$/.test(contact.trim())) e.dr_contact = "Escribe un correo válido, por ejemplo nombre@correo.com.";
        if (channel === "phone" && !/^[0-9 +()-]{7,20}$/.test(contact.trim())) e.dr_contact = "Escribe un celular válido, solo números.";
        if (needsDescription && description.trim().length < 10) e.dr_description = "Cuéntanos qué datos hay que corregir o cuál es tu queja.";
        if (!accept) e.dr_accept = "Debes aceptar para que podamos tramitar tu solicitud.";
        return e;
    }

    async function handleSubmit(ev: React.FormEvent) {
        ev.preventDefault();
        setServerError("");
        const e = validate();
        setErrors(e);
        const first = FIELD_ORDER.find((id) => e[id]);
        if (first) {
            document.getElementById(first)?.focus();
            return;
        }
        setSending(true);
        try {
            const res = await createDataRequest({
                type, requester_name: name.trim(), requester_document: documentId.trim(), acting_as: actingAs,
                on_behalf_of: actingAs === "representante" ? onBehalfOf.trim() : undefined,
                contact_channel: channel, contact_value: contact.trim(),
                description: description.trim() || undefined, accept_policy: accept,
            });
            setReceipt(res.data);
        } catch (err) {
            setServerError(apiErrorMessage(err, "No pudimos enviar tu solicitud. Inténtalo de nuevo o llámanos."));
        } finally {
            setSending(false);
        }
    }

    if (receipt) {
        return (
            <div className="rounded-2xl border border-slate-200 bg-white p-6 sm:p-8">
                <h2 ref={doneRef} tabIndex={-1} className="text-2xl font-extrabold text-slate-900">Recibimos tu solicitud</h2>
                <p className="mt-4 text-lg text-slate-800">
                    Tu número de radicado es <strong className="whitespace-nowrap">{receipt.radicado}</strong>. Guárdalo para cualquier consulta.
                </p>
                <ul className="mt-4 list-disc space-y-2 pl-5 text-slate-700">
                    <li>Solicitud: {receipt.type_label}.</li>
                    <li>
                        Te responderemos por {receipt.contact_channel === "email" ? "correo" : "celular"} a más tardar el{" "}
                        <strong>{format(parseISO(receipt.due_date), "EEEE d 'de' MMMM 'de' yyyy", { locale: es })}</strong>{" "}
                        ({receipt.business_days} días hábiles).
                    </li>
                    <li>Antes de entregarte información verificaremos tu identidad.</li>
                </ul>
                <Link href="/" className="mt-6 inline-flex min-h-12 items-center rounded-xl bg-indigo-700 px-6 font-bold text-white hover:bg-indigo-800">
                    Volver al inicio
                </Link>
            </div>
        );
    }

    if (isLoading) return <p className="text-slate-600">Cargando el formulario…</p>;
    if (isError) return <p role="alert" className="text-red-700">No pudimos cargar el formulario. Recarga la página o llámanos.</p>;

    const err = (id: string) => errors[id];
    const describedBy = (id: string, hint?: boolean) =>
        [hint && `${id}-ayuda`, err(id) && `${id}-error`].filter(Boolean).join(" ") || undefined;
    const errorText = (id: string) => err(id) && <p id={`${id}-error`} className="mt-1 text-sm font-medium text-red-700">{err(id)}</p>;

    return (
        <form noValidate onSubmit={handleSubmit} className="space-y-8 rounded-2xl border border-slate-200 bg-white p-6 sm:p-8">
            <fieldset aria-describedby={err("tipo_0") ? "tipo_0-error" : undefined}>
                <legend className={legendClass}>¿Qué quieres solicitar?</legend>
                <div className="mt-3 space-y-2">
                    {types.map((t, i) => (
                        <label key={t.value} htmlFor={`tipo_${i}`}
                            className={`flex cursor-pointer items-start gap-3 rounded-xl border p-4 ${type === t.value ? "border-indigo-600 bg-indigo-50" : "border-slate-200 hover:bg-slate-50"}`}>
                            <input id={`tipo_${i}`} type="radio" name="tipo" value={t.value} checked={type === t.value}
                                onChange={() => setType(t.value)} className="mt-1 h-5 w-5 shrink-0 accent-indigo-600" />
                            <span>
                                <span className="block font-bold text-slate-900">{t.label}</span>
                                <span className="text-sm text-slate-600">Respuesta en máximo {t.business_days} días hábiles</span>
                            </span>
                        </label>
                    ))}
                </div>
                {errorText("tipo_0")}
            </fieldset>

            <fieldset className="space-y-4">
                <legend className={legendClass}>Tus datos</legend>
                <div role="radiogroup" aria-label="¿La solicitud es sobre tus datos?" className="flex flex-wrap gap-3">
                    {([["titular", "Es sobre mis datos"], ["representante", "Soy representante legal (por ejemplo, de un menor)"]] as const).map(([value, text]) => (
                        <label key={value} htmlFor={`actua_${value}`}
                            className={`flex min-h-12 cursor-pointer items-center gap-3 rounded-xl border px-4 ${actingAs === value ? "border-indigo-600 bg-indigo-50" : "border-slate-200"}`}>
                            <input id={`actua_${value}`} type="radio" name="actua" checked={actingAs === value}
                                onChange={() => setActingAs(value)} className="h-5 w-5 accent-indigo-600" />
                            <span className="font-medium text-slate-900">{text}</span>
                        </label>
                    ))}
                </div>
                <div>
                    <label htmlFor="dr_name" className="block font-bold text-slate-900">Nombre completo</label>
                    <input id="dr_name" autoComplete="name" maxLength={100} value={name} onChange={(e) => setName(e.target.value)}
                        aria-invalid={!!err("dr_name")} aria-describedby={describedBy("dr_name")} className={inputClass(err("dr_name"))} />
                    {errorText("dr_name")}
                </div>
                <div>
                    <label htmlFor="dr_document" className="block font-bold text-slate-900">Número de documento</label>
                    <input id="dr_document" inputMode="text" maxLength={30} value={documentId} onChange={(e) => setDocumentId(e.target.value)}
                        aria-invalid={!!err("dr_document")} aria-describedby={describedBy("dr_document")} className={inputClass(err("dr_document"))} />
                    {errorText("dr_document")}
                </div>
                {actingAs === "representante" && (
                    <div>
                        <label htmlFor="dr_on_behalf" className="block font-bold text-slate-900">Nombre de la persona que representas</label>
                        <input id="dr_on_behalf" maxLength={100} value={onBehalfOf} onChange={(e) => setOnBehalfOf(e.target.value)}
                            aria-invalid={!!err("dr_on_behalf")} aria-describedby={describedBy("dr_on_behalf")} className={inputClass(err("dr_on_behalf"))} />
                        {errorText("dr_on_behalf")}
                    </div>
                )}
            </fieldset>

            <fieldset className="space-y-4">
                <legend className={legendClass}>¿Cómo te respondemos?</legend>
                <div className="flex flex-wrap gap-3">
                    {([["email", "Por correo"], ["phone", "Por celular"]] as const).map(([value, text]) => (
                        <label key={value} htmlFor={`canal_${value}`}
                            className={`flex min-h-12 cursor-pointer items-center gap-3 rounded-xl border px-4 ${channel === value ? "border-indigo-600 bg-indigo-50" : "border-slate-200"}`}>
                            <input id={`canal_${value}`} type="radio" name="canal" checked={channel === value}
                                onChange={() => { setChannel(value); setContact(""); }} className="h-5 w-5 accent-indigo-600" />
                            <span className="font-medium text-slate-900">{text}</span>
                        </label>
                    ))}
                </div>
                <div>
                    <label htmlFor="dr_contact" className="block font-bold text-slate-900">{channel === "email" ? "Correo electrónico" : "Celular"}</label>
                    <input id="dr_contact" type={channel === "email" ? "email" : "tel"} autoComplete={channel === "email" ? "email" : "tel"}
                        inputMode={channel === "email" ? "email" : "tel"} maxLength={120} value={contact} onChange={(e) => setContact(e.target.value)}
                        aria-invalid={!!err("dr_contact")} aria-describedby={describedBy("dr_contact")} className={inputClass(err("dr_contact"))} />
                    {errorText("dr_contact")}
                </div>
            </fieldset>

            <div>
                <label htmlFor="dr_description" className="block text-lg font-extrabold text-slate-900">
                    Detalles {needsDescription ? <span className="text-base font-normal text-slate-600">(obligatorio)</span> : <span className="text-base font-normal text-slate-600">(opcional)</span>}
                </label>
                <p id="dr_description-ayuda" className="text-sm text-slate-600">
                    {needsDescription ? "Cuéntanos qué datos hay que corregir y cuáles son los correctos, o cuál es tu queja." : "Cualquier dato que nos ayude a atender tu solicitud."}
                    {" "}No escribas información de tu salud.
                </p>
                <textarea id="dr_description" rows={4} maxLength={2000} value={description} onChange={(e) => setDescription(e.target.value)}
                    aria-invalid={!!err("dr_description")} aria-describedby={describedBy("dr_description", true)}
                    className={`${inputClass(err("dr_description"))} py-3`} />
                {errorText("dr_description")}
            </div>

            <div className="space-y-4">
                <PrivacyNotice id="aviso-privacidad-solicitud" />
                <div>
                    <label htmlFor="dr_accept" className="flex cursor-pointer items-start gap-3">
                        <input id="dr_accept" type="checkbox" checked={accept} onChange={(e) => setAccept(e.target.checked)}
                            aria-invalid={!!err("dr_accept")} aria-describedby={err("dr_accept") ? "dr_accept-error" : undefined}
                            className="mt-1 h-5 w-5 shrink-0 accent-indigo-600" />
                        <span className="text-slate-800">
                            Autorizo usar estos datos solo para verificar mi identidad y responder esta solicitud.
                        </span>
                    </label>
                    {err("dr_accept") && <p id="dr_accept-error" className="ml-8 mt-1 text-sm font-medium text-red-700">{err("dr_accept")}</p>}
                </div>
            </div>

            <div aria-live="assertive">
                {serverError && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 font-medium text-red-800">{serverError}</p>}
            </div>

            <button type="submit" disabled={sending}
                className="inline-flex min-h-12 w-full items-center justify-center rounded-xl bg-indigo-700 px-6 text-lg font-bold text-white hover:bg-indigo-800 disabled:opacity-60 sm:w-auto">
                {sending ? "Enviando…" : "Enviar solicitud"}
            </button>
        </form>
    );
}

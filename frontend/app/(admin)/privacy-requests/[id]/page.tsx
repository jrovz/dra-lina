"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format, parseISO } from "date-fns";
import { es } from "date-fns/locale";
import { apiErrorMessage, fetchAdminDataRequest, updateDataRequest } from "@/lib/api";
import DeadlineBadge from "@/components/admin/DeadlineBadge";
import type { DataRequestItem } from "@/lib/types";

const card = "rounded-2xl border border-slate-200 bg-white p-5 sm:p-6";
const h2 = "text-lg font-extrabold text-slate-900";
const primaryBtn = "inline-flex min-h-11 items-center rounded-xl bg-indigo-700 px-5 font-bold text-white hover:bg-indigo-800 disabled:opacity-60";
const secondaryBtn = "inline-flex min-h-11 items-center rounded-xl border border-slate-300 bg-white px-4 font-bold text-slate-800 hover:bg-slate-50 disabled:opacity-60";
const textarea = "mt-1 w-full rounded-xl border border-slate-300 bg-white p-3 text-slate-900 focus:border-indigo-600";

/** Qué hacer en el panel según el tipo de solicitud. */
const HOW_TO: Record<string, string> = {
    consulta: "Abre la ficha del paciente, usa «Exportar todos sus datos» y envía el archivo por el medio indicado.",
    prueba_autorizacion: "En la ficha del paciente está el historial de autorizaciones; la exportación incluye la versión de la política aceptada.",
    actualizacion: "En la ficha del paciente usa «Corregir datos» (o «Corregir» en el responsable legal).",
    revocatoria: "En la ficha del paciente usa «Revocar autorización».",
    supresion: "Exporta antes sus datos si los pidió, y luego usa «Suprimir datos» en la ficha. Si hay historia clínica, se conserva por obligación legal.",
    queja: "Revisa el caso y responde por el medio indicado.",
};

function fmt(value: string | null, pattern = "d MMM yyyy, h:mm a") {
    return value ? format(parseISO(value), pattern, { locale: es }) : "—";
}

export default function PrivacyRequestPage() {
    const params = useParams<{ id: string }>();
    const id = Number(params.id);
    const queryClient = useQueryClient();
    const [notice, setNotice] = useState("");
    const [error, setError] = useState("");
    const [panel, setPanel] = useState<"" | "extend" | "close">("");
    const [reason, setReason] = useState("");
    const [closeStatus, setCloseStatus] = useState<"respondida" | "rechazada">("respondida");
    const [summary, setSummary] = useState("");

    const { data, isLoading, isError } = useQuery({
        queryKey: ["admin-data-request", id],
        queryFn: () => fetchAdminDataRequest(id),
        enabled: Number.isInteger(id) && id > 0,
    });
    const item = data?.data;

    const mutation = useMutation({
        mutationFn: ({ body }: { body: Parameters<typeof updateDataRequest>[1]; message: string }) => updateDataRequest(id, body),
        onSuccess: (res, { message }) => {
            queryClient.setQueryData(["admin-data-request", id], res);
            queryClient.invalidateQueries({ queryKey: ["admin-data-requests"] });
            queryClient.invalidateQueries({ queryKey: ["dashboard-stats"] });
            setError("");
            setNotice(message);
            setPanel("");
            setReason("");
            setSummary("");
        },
        onError: (err) => { setNotice(""); setError(apiErrorMessage(err)); },
    });

    if (isLoading) return <p className="text-slate-600">Cargando la solicitud…</p>;
    if (isError || !item) {
        return (
            <div>
                <p className="text-red-700">No encontramos esta solicitud.</p>
                <Link href="/privacy-requests" className="mt-3 inline-block font-bold text-indigo-700 hover:underline">Volver a solicitudes</Link>
            </div>
        );
    }

    const open = item.days_left !== null;
    const update = (body: Parameters<typeof updateDataRequest>[1], message: string) => mutation.mutate({ body, message });

    return (
        <div className="space-y-6">
            <div>
                <Link href="/privacy-requests" className="text-sm font-bold text-indigo-700 hover:underline">← Solicitudes de datos</Link>
                <h1 className="mt-2 flex flex-wrap items-center gap-3 text-2xl font-extrabold text-slate-900">
                    {item.radicado}
                    <span className="rounded-full bg-slate-100 px-3 py-1 text-sm font-bold text-slate-800">{item.status_label}</span>
                    <DeadlineBadge daysLeft={item.days_left} />
                </h1>
                <p className="mt-1 text-slate-700">
                    {item.type_label} · {item.kind === "consulta" ? "Consulta" : "Reclamo"} · Recibida el {fmt(item.received_at)}
                </p>
            </div>

            <div aria-live="polite">
                {notice && <p role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 font-medium text-emerald-900">{notice}</p>}
                {error && <p role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 font-medium text-red-800">{error}</p>}
            </div>

            <section aria-labelledby="titulo-solicitante" className={card}>
                <h2 id="titulo-solicitante" className={h2}>Solicitante</h2>
                <dl className="mt-4 grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
                    {[
                        ["Nombre", item.requester_name],
                        ["Documento", item.requester_document],
                        ["Actúa como", item.acting_as === "representante" ? `Representante legal de ${item.on_behalf_of}` : "Titular"],
                        ["Responder por", `${item.contact_channel === "email" ? "Correo" : "Celular"}: ${item.contact_value}`],
                        ["Fecha límite", `${fmt(item.due_date, "EEEE d 'de' MMMM 'de' yyyy")}${item.extended_at ? " (prorrogada)" : ""}`],
                        ["Política aceptada", item.policy_version],
                    ].map(([k, v]) => (
                        <div key={k}>
                            <dt className="text-slate-600">{k}</dt>
                            <dd className="font-bold text-slate-900">{v}</dd>
                        </div>
                    ))}
                </dl>
                {item.description && (
                    <div className="mt-4">
                        <h3 className="text-sm text-slate-600">Detalles</h3>
                        <p className="mt-1 whitespace-pre-line text-slate-900">{item.description}</p>
                    </div>
                )}
                {item.extension_reason && (
                    <p className="mt-4 text-sm text-slate-700"><strong>Motivo de la prórroga:</strong> {item.extension_reason}</p>
                )}
                {item.response_summary && (
                    <p className="mt-4 text-sm text-slate-700">
                        <strong>Respuesta ({fmt(item.responded_at)}):</strong> {item.response_summary}
                    </p>
                )}
            </section>

            <PatientLink item={item} disabled={!open || mutation.isPending}
                onLink={(pid) => update({ patient_id: pid }, pid ? "Solicitud enlazada al paciente." : "Se quitó el enlace con el paciente.")} />

            {open && (
                <section aria-labelledby="titulo-tramite" className={card}>
                    <h2 id="titulo-tramite" className={h2}>Trámite</h2>
                    <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-slate-700">
                        <li>Verifica la identidad del solicitante (documento y, si es representante, el parentesco) antes de entregar información.</li>
                        <li>{HOW_TO[item.type] ?? "Atiende la solicitud desde la ficha del paciente."}</li>
                        <li>Responde por el medio indicado y cierra la solicitud con un resumen de la respuesta.</li>
                    </ol>

                    <div className="mt-4 flex flex-wrap gap-2">
                        {item.status === "recibida" && (
                            <button type="button" className={secondaryBtn} disabled={mutation.isPending}
                                onClick={() => update({ status: "en_tramite" }, "Solicitud marcada en trámite.")}>
                                Marcar en trámite
                            </button>
                        )}
                        <button type="button" className={secondaryBtn} aria-expanded={panel === "extend"} aria-controls="panel-prorroga"
                            disabled={!item.can_extend} onClick={() => setPanel(panel === "extend" ? "" : "extend")}>
                            Prorrogar plazo{item.extended_at ? " (ya prorrogada)" : item.overdue ? " (ya venció)" : ""}
                        </button>
                        <button type="button" className={primaryBtn} aria-expanded={panel === "close"} aria-controls="panel-cerrar"
                            onClick={() => setPanel(panel === "close" ? "" : "close")}>
                            Cerrar con respuesta
                        </button>
                    </div>

                    {panel === "extend" && (
                        <form id="panel-prorroga" className="mt-4 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950"
                            onSubmit={(e) => { e.preventDefault(); update({ extend: { reason: reason.trim() } }, "Plazo prorrogado. Informa al titular el motivo y la nueva fecha."); }}>
                            <p>
                                La ley permite una sola prórroga de {item.kind === "consulta" ? 5 : 8} días hábiles. Debes informar al
                                titular el motivo y la nueva fecha <strong>antes</strong> de que venza el plazo actual.
                            </p>
                            <label htmlFor="motivo-prorroga" className="mt-3 block font-bold">Motivo de la prórroga</label>
                            <textarea id="motivo-prorroga" rows={3} maxLength={1000} value={reason}
                                onChange={(e) => setReason(e.target.value)} className={textarea} />
                            <div className="mt-3 flex flex-wrap gap-2">
                                <button type="submit" className={primaryBtn} disabled={reason.trim().length < 10 || mutation.isPending}>Prorrogar</button>
                                <button type="button" className={secondaryBtn} onClick={() => setPanel("")}>Cancelar</button>
                            </div>
                        </form>
                    )}

                    {panel === "close" && (
                        <form id="panel-cerrar" className="mt-4 rounded-xl border border-slate-300 bg-slate-50 p-4 text-sm"
                            onSubmit={(e) => {
                                e.preventDefault();
                                update({ status: closeStatus, response_summary: summary.trim() },
                                    closeStatus === "respondida" ? "Solicitud cerrada como respondida." : "Solicitud cerrada como rechazada.");
                            }}>
                            <fieldset>
                                <legend className="font-bold text-slate-900">Resultado</legend>
                                <div className="mt-2 flex flex-wrap gap-4">
                                    {([["respondida", "Respondida"], ["rechazada", "Rechazada (por ejemplo, no se pudo verificar la identidad)"]] as const).map(([v, t]) => (
                                        <label key={v} htmlFor={`cierre_${v}`} className="flex min-h-11 items-center gap-2">
                                            <input id={`cierre_${v}`} type="radio" name="cierre" checked={closeStatus === v}
                                                onChange={() => setCloseStatus(v)} className="h-5 w-5 accent-indigo-600" />
                                            {t}
                                        </label>
                                    ))}
                                </div>
                            </fieldset>
                            <label htmlFor="resumen-respuesta" className="mt-3 block font-bold text-slate-900">Resumen de la respuesta enviada</label>
                            <p className="text-slate-600">Queda como constancia. No incluyas datos de salud.</p>
                            <textarea id="resumen-respuesta" rows={3} maxLength={4000} value={summary}
                                onChange={(e) => setSummary(e.target.value)} className={textarea} />
                            <div className="mt-3 flex flex-wrap gap-2">
                                <button type="submit" className={primaryBtn} disabled={summary.trim().length < 10 || mutation.isPending}>Cerrar solicitud</button>
                                <button type="button" className={secondaryBtn} onClick={() => setPanel("")}>Cancelar</button>
                            </div>
                        </form>
                    )}
                </section>
            )}
        </div>
    );
}

function PatientLink({ item, disabled, onLink }: { item: DataRequestItem; disabled: boolean; onLink: (id: number | null) => void }) {
    const matches = item.matching_patients ?? [];
    return (
        <section aria-labelledby="titulo-paciente" className={card}>
            <h2 id="titulo-paciente" className={h2}>Paciente</h2>
            {item.patient ? (
                <div className="mt-3 flex flex-wrap items-center gap-3">
                    <Link href={`/patients/${item.patient.id}`} className="font-bold text-indigo-700 underline-offset-2 hover:underline">
                        Abrir la ficha de {item.patient.name}
                    </Link>
                    {!disabled && <button type="button" className={secondaryBtn} onClick={() => onLink(null)}>Quitar enlace</button>}
                </div>
            ) : matches.length > 0 ? (
                <>
                    <p className="mt-1 text-sm text-slate-600">Pacientes con el mismo documento del solicitante. Enlázalo después de verificar su identidad.</p>
                    <ul className="mt-3 space-y-2">
                        {matches.map((m) => (
                            <li key={m.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 p-3 text-sm">
                                <span>
                                    <Link href={`/patients/${m.id}`} className="font-bold text-indigo-700 hover:underline">{m.name}</Link>
                                    <span className="block text-slate-600">
                                        {m.match === "titular" ? `Documento ${m.document_id}` : "El solicitante es su responsable legal"}
                                    </span>
                                </span>
                                {!disabled && <button type="button" className={secondaryBtn} onClick={() => onLink(m.id)}>Enlazar</button>}
                            </li>
                        ))}
                    </ul>
                </>
            ) : (
                <p className="mt-2 text-sm text-slate-700">
                    No hay pacientes con el documento {item.requester_document}. Búscalo en{" "}
                    <Link href="/patients" className="font-bold text-indigo-700 hover:underline">Pacientes</Link>; si no existe,
                    responde al titular que no tenemos datos suyos.
                </p>
            )}
        </section>
    );
}

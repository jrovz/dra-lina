"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { format, parseISO } from "date-fns";
import { es } from "date-fns/locale";
import { fetchAdminDataRequests } from "@/lib/api";
import DeadlineBadge from "@/components/admin/DeadlineBadge";

const FILTERS = [
    { value: "open", label: "Abiertas" },
    { value: "recibida", label: "Recibidas" },
    { value: "en_tramite", label: "En trámite" },
    { value: "respondida", label: "Respondidas" },
    { value: "rechazada", label: "Rechazadas" },
    { value: "all", label: "Todas" },
];

export default function PrivacyRequestsPage() {
    const [status, setStatus] = useState("open");
    const [page, setPage] = useState(1);
    const { data, isLoading, isError } = useQuery({
        queryKey: ["admin-data-requests", status, page],
        queryFn: () => fetchAdminDataRequests(status, page),
    });
    const rows = data?.data ?? [];
    const pagination = data?.pagination;

    return (
        <div>
            <div className="flex flex-wrap items-end justify-between gap-4">
                <div>
                    <h1 className="text-2xl font-extrabold text-slate-900">Solicitudes de datos</h1>
                    <p className="mt-1 max-w-2xl text-slate-600">
                        Lo que los titulares piden sobre sus datos (Ley 1581). Consultas: 10 días hábiles; reclamos: 15.
                        Los festivos ya están descontados.
                    </p>
                </div>
                <div>
                    <label htmlFor="filtro-solicitudes" className="block text-sm font-bold text-slate-800">Mostrar</label>
                    <select id="filtro-solicitudes" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}
                        className="mt-1 min-h-11 rounded-xl border border-slate-300 bg-white px-3 text-slate-900">
                        {FILTERS.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
                    </select>
                </div>
            </div>

            <div className="mt-6 overflow-x-auto rounded-2xl border border-slate-100 bg-white">
                <table className="w-full min-w-[820px]">
                    <caption className="sr-only">Solicitudes de datos personales, {FILTERS.find((f) => f.value === status)?.label.toLowerCase()}</caption>
                    <thead className="bg-slate-50 text-sm text-slate-700">
                        <tr>
                            <th scope="col" className="px-5 py-3 text-left font-bold">Radicado</th>
                            <th scope="col" className="px-5 py-3 text-left font-bold">Solicitud</th>
                            <th scope="col" className="px-5 py-3 text-left font-bold">Solicitante</th>
                            <th scope="col" className="px-5 py-3 text-left font-bold">Estado</th>
                            <th scope="col" className="px-5 py-3 text-left font-bold">Plazo</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                        {isLoading ? [...Array(4)].map((_, i) => (
                            <tr key={i}><td colSpan={5} className="px-5 py-4"><div className="h-4 animate-pulse rounded bg-slate-100" /></td></tr>
                        )) : isError ? (
                            <tr><td colSpan={5} className="px-5 py-6 text-red-700">No pudimos cargar las solicitudes. Inténtalo de nuevo.</td></tr>
                        ) : rows.length === 0 ? (
                            <tr><td colSpan={5} className="px-5 py-6 text-slate-600">
                                {status === "open" ? "No hay solicitudes abiertas." : "No hay solicitudes con este estado."}
                            </td></tr>
                        ) : rows.map((r) => (
                            <tr key={r.id} className={r.overdue ? "bg-red-50/60" : "hover:bg-slate-50/50"}>
                                <td className="px-5 py-3 text-sm">
                                    <Link href={`/privacy-requests/${r.id}`} className="font-bold text-indigo-700 underline-offset-2 hover:underline">
                                        {r.radicado}
                                    </Link>
                                    <span className="block text-slate-600">{format(parseISO(r.received_at), "d MMM yyyy", { locale: es })}</span>
                                </td>
                                <td className="px-5 py-3 text-sm text-slate-800">
                                    {r.type_label}
                                    <span className="block text-slate-600">{r.kind === "consulta" ? "Consulta" : "Reclamo"}</span>
                                </td>
                                <td className="px-5 py-3 text-sm text-slate-800">
                                    {r.requester_name}
                                    {r.acting_as === "representante" && <span className="block text-slate-600">en nombre de {r.on_behalf_of}</span>}
                                </td>
                                <td className="px-5 py-3 text-sm text-slate-800">{r.status_label}</td>
                                <td className="px-5 py-3 text-sm">
                                    <DeadlineBadge daysLeft={r.days_left} />
                                    <span className="block text-slate-600">
                                        Límite: {format(parseISO(r.due_date), "d MMM yyyy", { locale: es })}{r.extended_at ? " (prorrogada)" : ""}
                                    </span>
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>

            {pagination && pagination.pages > 1 && (
                <nav aria-label="Páginas de solicitudes" className="mt-4 flex flex-wrap justify-center gap-2">
                    {Array.from({ length: pagination.pages }, (_, i) => i + 1).map((n) => (
                        <button key={n} type="button" onClick={() => setPage(n)} aria-current={n === page ? "page" : undefined}
                            aria-label={`Página ${n}`}
                            className={`min-h-11 min-w-11 rounded-full font-bold ${n === page ? "bg-indigo-700 text-white" : "text-slate-700 hover:bg-slate-100"}`}>
                            {n}
                        </button>
                    ))}
                </nav>
            )}
        </div>
    );
}

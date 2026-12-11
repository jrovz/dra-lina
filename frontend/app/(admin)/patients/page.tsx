"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import { es } from "date-fns/locale";
import { fetchAdminPatients } from "@/lib/api";

export default function PatientsPage() {
    const [page, setPage] = useState(1);
    const [search, setSearch] = useState("");
    const [query, setQuery] = useState("");

    const { data, isLoading, isError } = useQuery({
        queryKey: ["admin-patients", page, query],
        queryFn: () => fetchAdminPatients(page, query),
    });
    const patients = data?.data ?? [];
    const pagination = data?.pagination;

    return (
        <div>
            <h1 className="text-2xl font-extrabold text-slate-900">Pacientes</h1>
            <p className="mt-1 text-slate-600">
                Consulta, corrige, exporta o suprime los datos de un paciente cuando lo solicite (Ley 1581).
                También puedes buscar por el responsable legal de un menor.
            </p>

            <form role="search" className="mt-5 flex flex-wrap gap-2"
                onSubmit={(e) => { e.preventDefault(); setPage(1); setQuery(search); }}>
                <label htmlFor="buscar-paciente" className="sr-only">Buscar paciente</label>
                <input id="buscar-paciente" type="search" value={search} onChange={(e) => setSearch(e.target.value)}
                    placeholder="Nombre, documento o celular"
                    className="min-h-11 w-full max-w-md flex-1 rounded-xl border border-slate-300 bg-white px-4 text-slate-900 focus:border-indigo-600" />
                <button type="submit" className="min-h-11 rounded-xl bg-indigo-700 px-5 font-bold text-white hover:bg-indigo-800">
                    Buscar
                </button>
                {query && (
                    <button type="button" onClick={() => { setSearch(""); setQuery(""); setPage(1); }}
                        className="min-h-11 rounded-xl px-4 font-bold text-slate-700 hover:bg-slate-100">
                        Limpiar
                    </button>
                )}
            </form>

            <div className="mt-6 overflow-x-auto rounded-2xl border border-slate-100 bg-white">
                <table className="w-full min-w-[760px]">
                    <caption className="sr-only">Pacientes registrados{query ? `, resultados para «${query}»` : ""}</caption>
                    <thead className="bg-slate-50 text-sm text-slate-700">
                        <tr>
                            <th scope="col" className="px-5 py-3 text-left font-bold">Paciente</th>
                            <th scope="col" className="px-5 py-3 text-left font-bold">Documento</th>
                            <th scope="col" className="px-5 py-3 text-left font-bold">Celular</th>
                            <th scope="col" className="px-5 py-3 text-left font-bold">Citas</th>
                            <th scope="col" className="px-5 py-3 text-left font-bold">Autorización</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                        {isLoading ? [...Array(5)].map((_, i) => (
                            <tr key={i}><td colSpan={5} className="px-5 py-4"><div className="h-4 animate-pulse rounded bg-slate-100" /></td></tr>
                        )) : isError ? (
                            <tr><td colSpan={5} className="px-5 py-6 text-red-700">No pudimos cargar los pacientes. Inténtalo de nuevo.</td></tr>
                        ) : patients.length === 0 ? (
                            <tr><td colSpan={5} className="px-5 py-6 text-slate-600">
                                {query ? `No hay pacientes que coincidan con «${query}».` : "Todavía no hay pacientes."}
                            </td></tr>
                        ) : patients.map((p) => (
                            <tr key={p.id} className="hover:bg-slate-50/50">
                                <td className="px-5 py-3 text-sm">
                                    <span className="flex flex-wrap items-center gap-2">
                                        <Link href={`/patients/${p.id}`} className="font-bold text-indigo-700 underline-offset-2 hover:underline">
                                            {p.name}
                                        </Link>
                                        {p.has_minor_appointments && !p.anonymized_at && (
                                            <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-bold text-amber-900">Menor</span>
                                        )}
                                        {p.anonymized_at && (
                                            <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs font-bold text-slate-700">Datos suprimidos</span>
                                        )}
                                    </span>
                                    <span className="block text-slate-600">{p.age} {p.age === 1 ? "año" : "años"}</span>
                                </td>
                                <td className="px-5 py-3 text-sm text-slate-700">{p.document_id}</td>
                                <td className="px-5 py-3 text-sm text-slate-700">{p.phone ?? <span className="text-slate-600">—</span>}</td>
                                <td className="px-5 py-3 text-sm text-slate-700">
                                    {p.appointments_count}
                                    {p.last_appointment && (
                                        <span className="block text-slate-600">
                                            Última: {format(new Date(p.last_appointment), "d MMM yyyy", { locale: es })}
                                        </span>
                                    )}
                                </td>
                                <td className="px-5 py-3 text-sm">
                                    {p.consent_active
                                        ? <span className="font-medium text-emerald-800">Vigente</span>
                                        : <span className="font-medium text-slate-700">Revocada o sin registro</span>}
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>

            {pagination && pagination.pages > 1 && (
                <nav aria-label="Páginas de pacientes" className="mt-4 flex flex-wrap justify-center gap-2">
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

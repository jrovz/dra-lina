"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { fetchDashboardStats } from "@/lib/api";

function StatsCard({ label, value, note }: { label: string; value: number; note?: string }) {
    return (
        <div className="bg-white rounded-2xl border border-slate-200 p-5">
            <p className="font-medium text-slate-700">{label}</p>
            <p className="mt-1 text-3xl font-extrabold text-slate-900">{value}</p>
            {note && value > 0 && <p className="mt-2 text-sm text-amber-800">{note}</p>}
        </div>
    );
}

export default function DashboardPage() {
    const { data, isLoading } = useQuery({
        queryKey: ["dashboard-stats"],
        queryFn: fetchDashboardStats,
        refetchInterval: 30000,
    });

    const stats = data?.data;

    return (
        <div>
            <h1 className="text-2xl font-extrabold text-slate-900">Resumen</h1>
            <p className="mt-1 text-slate-600">Cifras del consultorio. Se actualizan cada 30 segundos.</p>

            {isLoading ? (
                <div className="mt-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                    {[...Array(8)].map((_, i) => (
                        <div key={i} className="bg-white rounded-2xl border border-slate-200 p-5 animate-pulse">
                            <div className="h-4 w-24 bg-slate-100 rounded" />
                            <div className="mt-2 h-8 w-16 bg-slate-100 rounded" />
                        </div>
                    ))}
                </div>
            ) : stats && (
                <div className="mt-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                    <StatsCard label="Citas hoy" value={stats.appointments_today} />
                    <StatsCard label="Citas de menores hoy" value={stats.minors_today}
                        note="Verifica en recepción que quien acompaña es el responsable registrado." />
                    <StatsCard label="Citas pendientes" value={stats.appointments_pending} />
                    <div className={`rounded-2xl border p-5 ${stats.data_requests_overdue > 0 ? "border-red-300 bg-red-50" : "border-slate-200 bg-white"}`}>
                        <p className="font-medium text-slate-700">Solicitudes de datos abiertas</p>
                        <p className="mt-1 text-3xl font-extrabold text-slate-900">{stats.data_requests_open}</p>
                        {stats.data_requests_overdue > 0 && (
                            <p className="mt-2 text-sm font-bold text-red-800">
                                {stats.data_requests_overdue} vencida{stats.data_requests_overdue === 1 ? "" : "s"}: la ley exige responder en plazo.
                            </p>
                        )}
                        {stats.data_requests_open > 0 && (
                            <Link href="/privacy-requests" className="mt-2 inline-block text-sm font-bold text-indigo-700 hover:underline">Ver solicitudes</Link>
                        )}
                    </div>
                    <StatsCard label="Artículos publicados" value={stats.posts_published} />
                    <StatsCard label="Artículos en borrador" value={stats.posts_draft} />
                    <StatsCard label="Médicos" value={stats.doctors_count} />
                    <StatsCard label="Pacientes" value={stats.patients_count} />
                </div>
            )}
        </div>
    );
}

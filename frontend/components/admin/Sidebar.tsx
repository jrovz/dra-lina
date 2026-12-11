"use client";

import Link from "next/link";
import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useAuthStore } from "@/lib/store";
import { logout } from "@/lib/api";

const navItems = [
    { href: "/dashboard", label: "Resumen", icon: "M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6" },
    { href: "/appointments", label: "Citas", icon: "M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" },
    { href: "/patients", label: "Pacientes", icon: "M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" },
    { href: "/privacy-requests", label: "Solicitudes de datos", icon: "M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" },
    { href: "/doctors", label: "Médicos y horarios", icon: "M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z" },
    { href: "/services", label: "Servicios", icon: "M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" },
    { href: "/posts", label: "Blog", icon: "M19 20H5a2 2 0 01-2-2V6a2 2 0 012-2h10a2 2 0 012 2v1m2 13a2 2 0 01-2-2V7m2 13a2 2 0 002-2V9a2 2 0 00-2-2h-2m-4-3H9M7 16h6M7 8h6v4H7V8z" },
];

export default function Sidebar({ isOpen = false, onClose }: { isOpen?: boolean; onClose?: () => void }) {
    const pathname = usePathname();
    const router = useRouter();
    const { user, clearAuth } = useAuthStore();

    useEffect(() => {
        if (!isOpen) return;
        const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose?.();
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [isOpen, onClose]);

    async function handleLogout() {
        try { await logout(); } catch { /* la sesión local se borra igualmente */ }
        clearAuth();
        router.replace("/login");
    }

    return (
        <>
            {isOpen && (
                <div aria-hidden="true" className="fixed inset-0 z-40 bg-slate-900/40 md:hidden" onClick={onClose} />
            )}

            <aside id="menu-panel" aria-label="Menú del panel"
                className={`fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform duration-200 ${isOpen ? "translate-x-0" : "-translate-x-full md:translate-x-0"}`}>
                <div className="flex h-16 items-center justify-between border-b border-slate-200 px-5">
                    <Link href="/dashboard" className="leading-tight">
                        <span className="block text-lg font-extrabold text-slate-900">Dra. Lina</span>
                        <span className="block text-sm text-slate-600">Panel de administración</span>
                    </Link>
                    <button type="button" onClick={onClose} aria-label="Cerrar menú"
                        className="md:hidden inline-flex h-11 w-11 items-center justify-center rounded-lg text-slate-700 hover:bg-slate-100">
                        <svg aria-hidden="true" className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                        </svg>
                    </button>
                </div>

                <nav aria-label="Secciones del panel" className="flex-1 px-3 py-4">
                    <ul className="space-y-1">
                        {navItems.map((item) => {
                            const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
                            return (
                                <li key={item.href}>
                                    <Link href={item.href} onClick={onClose} aria-current={active ? "page" : undefined}
                                        className={`flex min-h-11 items-center gap-3 rounded-xl px-3 font-medium transition-colors ${active ? "bg-indigo-50 text-indigo-800" : "text-slate-700 hover:bg-slate-100"}`}>
                                        <svg aria-hidden="true" className="h-5 w-5 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
                                            <path strokeLinecap="round" strokeLinejoin="round" d={item.icon} />
                                        </svg>
                                        {item.label}
                                    </Link>
                                </li>
                            );
                        })}
                    </ul>
                </nav>

                <div className="border-t border-slate-200 p-4">
                    <p className="truncate font-medium text-slate-900">{user?.username}</p>
                    <button type="button" onClick={handleLogout}
                        className="mt-2 inline-flex min-h-11 w-full items-center justify-center rounded-xl border border-slate-300 font-bold text-slate-700 hover:bg-slate-100">
                        Cerrar sesión
                    </button>
                    <Link href="/" className="mt-2 inline-flex min-h-11 w-full items-center justify-center text-sm text-slate-600 hover:text-slate-900">
                        Ver la web pública
                    </Link>
                </div>
            </aside>
        </>
    );
}

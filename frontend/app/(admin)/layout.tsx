"use client";

import { useEffect, useState } from "react";
import { useRouter, usePathname } from "next/navigation";
import { useAuthStore } from "@/lib/store";
import Sidebar from "@/components/admin/Sidebar";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
    const router = useRouter();
    const pathname = usePathname();
    const { isAuthenticated, hydrated, hydrate } = useAuthStore();
    const [isSidebarOpen, setIsSidebarOpen] = useState(false);

    useEffect(() => {
        hydrate();
    }, [hydrate]);

    // Solo se redirige cuando ya se leyó la sesión guardada (antes, al recargar, se expulsaba al login)
    useEffect(() => {
        if (hydrated && !isAuthenticated && pathname !== "/login") {
            router.replace("/login");
        }
    }, [hydrated, isAuthenticated, pathname, router]);

    if (pathname === "/login") {
        return <>{children}</>;
    }

    if (!hydrated || !isAuthenticated) {
        return (
            <p role="status" className="p-8 text-slate-600">Cargando el panel…</p>
        );
    }

    return (
        <div className="min-h-screen bg-slate-50 md:pl-64">
            <Sidebar isOpen={isSidebarOpen} onClose={() => setIsSidebarOpen(false)} />
            <div className="flex min-w-0 flex-col">
                <div className="md:hidden sticky top-0 z-30 flex items-center justify-between border-b border-slate-200 bg-white px-4 h-14">
                    <p className="font-extrabold text-slate-900">Panel de la Dra. Lina</p>
                    <button
                        type="button"
                        onClick={() => setIsSidebarOpen(true)}
                        aria-label="Abrir menú"
                        aria-expanded={isSidebarOpen}
                        aria-controls="menu-panel"
                        className="inline-flex h-11 w-11 items-center justify-center rounded-lg text-slate-700 hover:bg-slate-100"
                    >
                        <svg aria-hidden="true" className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 7h16M4 12h16M4 17h16" />
                        </svg>
                    </button>
                </div>
                {/* El <main> lo pone el layout raíz; aquí solo el contenedor */}
                <div className="flex-1 p-4 md:p-8 overflow-x-hidden">
                    {children}
                </div>
            </div>
        </div>
    );
}

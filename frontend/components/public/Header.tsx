"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { isAdminPath, PUBLIC_NAV } from "@/lib/routes";

export default function Header() {
    const pathname = usePathname();
    // El menú guarda la ruta en la que se abrió: al navegar se cierra solo
    const [openAt, setOpenAt] = useState<string | null>(null);
    const open = openAt === pathname;
    const setOpen = (value: boolean) => setOpenAt(value ? pathname : null);

    useEffect(() => {
        if (!open) return;
        const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpenAt(null);
        window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [open]);

    if (isAdminPath(pathname)) return null;

    const linkClass = (href: string) =>
        `inline-flex items-center min-h-11 px-1 text-[0.95rem] font-medium transition-colors ${
            pathname === href ? "text-indigo-700" : "text-slate-700 hover:text-indigo-700"
        }`;

    return (
        <header className="fixed inset-x-0 top-0 z-50 bg-white/90 backdrop-blur border-b border-slate-200/70">
            <nav aria-label="Principal" className="mx-auto max-w-6xl px-5 sm:px-6 h-16 flex items-center justify-between">
                <Link href="/" className="flex flex-col leading-none min-h-11 justify-center">
                    <span className="text-lg font-extrabold tracking-tight text-slate-900">Dra. Lina</span>
                    <span className="text-xs text-slate-600">Medicina familiar y ecografía</span>
                </Link>

                <ul className="hidden md:flex items-center gap-7">
                    {PUBLIC_NAV.map((item) => (
                        <li key={item.href}>
                            <Link href={item.href} className={linkClass(item.href)}
                                aria-current={pathname === item.href ? "page" : undefined}>
                                {item.label}
                            </Link>
                        </li>
                    ))}
                    <li>
                        <Link href="/reservar"
                            className="inline-flex items-center min-h-11 px-5 rounded-full bg-gradient-to-r from-indigo-600 to-violet-600 text-white text-[0.95rem] font-bold hover:from-indigo-700 hover:to-violet-700 transition-colors">
                            Agendar cita
                        </Link>
                    </li>
                </ul>

                <button
                    type="button"
                    className="md:hidden inline-flex items-center justify-center w-11 h-11 -mr-2 rounded-lg text-slate-700 hover:bg-slate-100"
                    onClick={() => setOpen(!open)}
                    aria-expanded={open}
                    aria-controls="menu-movil"
                    aria-label={open ? "Cerrar menú" : "Abrir menú"}
                >
                    <svg aria-hidden="true" className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        {open ? (
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                        ) : (
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 7h16M4 12h16M4 17h16" />
                        )}
                    </svg>
                </button>
            </nav>

            {open && (
                <div id="menu-movil" className="md:hidden border-t border-slate-200 bg-white px-5 pb-6 pt-2 shadow-lg">
                    <ul>
                        {PUBLIC_NAV.map((item) => (
                            <li key={item.href}>
                                <Link href={item.href}
                                    aria-current={pathname === item.href ? "page" : undefined}
                                    className="flex items-center min-h-12 border-b border-slate-100 text-lg text-slate-800">
                                    {item.label}
                                </Link>
                            </li>
                        ))}
                    </ul>
                    <Link href="/reservar"
                        className="mt-5 flex items-center justify-center min-h-12 rounded-full bg-gradient-to-r from-indigo-600 to-violet-600 text-white text-lg font-bold">
                        Agendar cita
                    </Link>
                </div>
            )}
        </header>
    );
}

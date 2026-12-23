"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { isAdminPath, PUBLIC_NAV } from "@/lib/routes";

export default function Footer() {
    const pathname = usePathname();
    if (isAdminPath(pathname)) return null;

    return (
        <footer className="on-dark bg-slate-900 text-slate-300">
            <div className="mx-auto max-w-6xl px-5 sm:px-6 py-14 grid gap-10 md:grid-cols-[2fr_1fr_1fr]">
                <div className="max-w-sm">
                    <p className="text-xl font-extrabold text-white">Dra. Lina</p>
                    <p className="mt-3 text-slate-300">
                        Medicina general, salud familiar y ecografía clínica en Rovira, Tolima.
                    </p>
                </div>

                <nav aria-labelledby="pie-navegacion">
                    <h2 id="pie-navegacion" className="text-sm font-bold text-white">Navegación</h2>
                    <ul className="mt-2">
                        {[...PUBLIC_NAV, { href: "/reservar", label: "Agendar cita" }].map((item) => (
                            <li key={item.href}>
                                <Link href={item.href} className="inline-flex items-center min-h-10 hover:text-white">
                                    {item.label}
                                </Link>
                            </li>
                        ))}
                    </ul>
                </nav>

                <nav aria-labelledby="pie-legal">
                    <h2 id="pie-legal" className="text-sm font-bold text-white">Legal</h2>
                    <ul className="mt-2">
                        <li>
                            <Link href="/terminos" className="inline-flex items-center min-h-10 hover:text-white">
                                Términos y condiciones
                            </Link>
                        </li>
                        <li>
                            <Link href="/privacidad" className="inline-flex items-center min-h-10 hover:text-white">
                                Política de privacidad
                            </Link>
                        </li>
                        <li>
                            <Link href="/privacidad/solicitud" className="inline-flex items-center min-h-10 hover:text-white">
                                Ejercer mis derechos
                            </Link>
                        </li>
                    </ul>
                </nav>
            </div>

            <div className="border-t border-slate-800">
                <p className="mx-auto max-w-6xl px-5 sm:px-6 py-5 text-sm text-slate-400">
                    © {new Date().getFullYear()} Dra. Lina María Valencia Arias
                </p>
            </div>
        </footer>
    );
}

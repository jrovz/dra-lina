/** Rutas del panel: en ellas no se muestran la cabecera ni el pie públicos. */
const ADMIN_PREFIXES = ["/login", "/dashboard", "/posts", "/doctors", "/services", "/appointments"];

export function isAdminPath(pathname: string | null): boolean {
    return !!pathname && ADMIN_PREFIXES.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

export const PUBLIC_NAV = [
    { href: "/", label: "Inicio" },
    { href: "/doctores", label: "Médicos" },
    { href: "/blog", label: "Blog de salud" },
];

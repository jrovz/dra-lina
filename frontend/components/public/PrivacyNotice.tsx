import Link from "next/link";

/**
 * Aviso de privacidad corto (Decreto 1377 de 2013) para los formularios que recogen datos.
 * BORRADOR: texto pendiente de revisión legal (docs/plan-habeas-data.md, fase A).
 */
export default function PrivacyNotice({ id }: { id?: string }) {
    return (
        <p id={id} className="rounded-xl bg-slate-50 p-4 text-sm text-slate-700">
            El consultorio de la Dra. Lina María Valencia Arias, en Rovira (Tolima), es responsable de
            tus datos. Los usamos para agendar, confirmar y gestionar tus citas. Puedes conocer, actualizar,
            rectificar y suprimir tus datos, y revocar tu autorización, como explica la{" "}
            <Link href="/privacidad" className="font-bold text-indigo-700 underline underline-offset-2 hover:text-indigo-900">
                Política de Tratamiento de la Información
            </Link>.
        </p>
    );
}

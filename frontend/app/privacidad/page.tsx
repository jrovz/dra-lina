import Link from "next/link";
import { format, parseISO } from "date-fns";
import { es } from "date-fns/locale";
import { fetchPrivacyPolicy } from "@/lib/api";
import type { PrivacyPolicy } from "@/lib/types";

export const metadata = {
    title: "Política de Tratamiento de la Información",
    description: "Cómo trata el consultorio de la Dra. Lina María Valencia Arias tus datos personales (Ley 1581 de 2012).",
};

// La política se lee del backend en cada visita: así coincide con la versión que se registra al autorizar
export const dynamic = "force-dynamic";

/** Resalta los datos que aún faltan («pendiente») para que no pasen desapercibidos en el borrador. */
function WithPending({ text }: { text: string }) {
    const parts = text.split(/\b(pendiente)\b/);
    return (
        <>
            {parts.map((part, i) => part === "pendiente"
                ? <mark key={i} className="rounded bg-amber-100 px-1 font-bold text-amber-900">[pendiente]</mark>
                : part)}
        </>
    );
}

export default async function PrivacidadPage() {
    let policy: PrivacyPolicy | null = null;
    try {
        policy = (await fetchPrivacyPolicy()).data;
    } catch { /* API no disponible */ }

    return (
        <div className="pt-28 pb-16 md:pt-32 md:pb-24">
            <div className="mx-auto max-w-[44rem] px-5 sm:px-6">
                <h1 className="text-4xl font-extrabold tracking-tight text-slate-900">
                    Política de Tratamiento de la Información
                </h1>

                {!policy ? (
                    <p role="alert" className="mt-8 rounded-xl border border-red-200 bg-red-50 p-4 text-red-800">
                        No pudimos cargar la política en este momento. Recarga la página en unos minutos.
                    </p>
                ) : (
                    <>
                        <p className="mt-3 text-slate-600">
                            Versión {policy.version}
                            {" · "}
                            {policy.effective_date
                                ? `Vigente desde el ${format(parseISO(policy.effective_date), "d 'de' MMMM 'de' yyyy", { locale: es })}`
                                : "Fecha de vigencia pendiente"}
                        </p>

                        {policy.is_draft && (
                            <p className="mt-6 rounded-xl border border-amber-300 bg-amber-50 p-4 text-amber-950">
                                <strong>Borrador:</strong> este texto está pendiente de revisión legal y puede cambiar.
                            </p>
                        )}

                        <nav aria-labelledby="indice-politica" className="mt-8 rounded-2xl bg-slate-50 p-5">
                            <h2 id="indice-politica" className="font-extrabold text-slate-900">Contenido</h2>
                            <ol className="mt-2 grid list-decimal gap-1 pl-5 text-slate-700 sm:grid-cols-2">
                                {policy.sections.map((s) => (
                                    <li key={s.id}>
                                        <a href={`#${s.id}`} className="underline-offset-2 hover:text-indigo-800 hover:underline">{s.title}</a>
                                    </li>
                                ))}
                            </ol>
                        </nav>

                        <div className="mt-8 space-y-8 text-slate-700">
                            {policy.sections.map((s, i) => (
                                <section key={s.id} id={s.id} aria-labelledby={`titulo-${s.id}`} className="scroll-mt-28">
                                    <h2 id={`titulo-${s.id}`} className="mb-2 text-xl font-extrabold text-slate-900">
                                        {i + 1}. {s.title}
                                    </h2>
                                    <div className="space-y-3">
                                        {s.blocks.map((b, j) => b.type === "p" ? (
                                            <p key={j}><WithPending text={b.text} /></p>
                                        ) : (
                                            <ul key={j} className="list-disc space-y-1 pl-5">
                                                {b.items.map((item, k) => <li key={k}><WithPending text={item} /></li>)}
                                            </ul>
                                        ))}
                                    </div>
                                    {s.id === "procedimiento" && (
                                        <Link href="/privacidad/solicitud"
                                            className="mt-4 inline-flex min-h-12 items-center rounded-xl bg-indigo-700 px-6 font-bold text-white hover:bg-indigo-800">
                                            Ejercer mis derechos
                                        </Link>
                                    )}
                                </section>
                            ))}
                        </div>

                        <p className="mt-10 break-all text-xs text-slate-500">
                            Huella del texto de esta versión: {policy.content_hash}
                        </p>
                    </>
                )}
            </div>
        </div>
    );
}

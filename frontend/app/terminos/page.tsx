import Link from "next/link";

export const metadata = {
    title: "Términos y condiciones",
    description: "Términos y condiciones del consultorio de la Dra. Lina María Valencia Arias.",
};

export default function TerminosPage() {
    return (
        <div className="pt-28 pb-16 md:pt-32 md:pb-24">
            <div className="mx-auto max-w-[44rem] px-5 sm:px-6">
                <h1 className="text-4xl font-extrabold tracking-tight text-slate-900">
                    Términos y condiciones
                </h1>

                <div className="mt-8 space-y-8 text-slate-700">
                    <section>
                        <h2 className="text-xl font-extrabold text-slate-900 mb-2">
                            1. Información General
                        </h2>
                        <p>
                            Este sitio web es operado por el consultorio médico de la
                            Dra. Lina María Valencia Arias, ubicado en Rovira, Tolima, Colombia.
                            Al utilizar este sitio web, usted acepta cumplir con estos términos
                            y condiciones.
                        </p>
                    </section>

                    <section>
                        <h2 className="text-xl font-extrabold text-slate-900 mb-2">
                            2. Servicios Médicos
                        </h2>
                        <p>
                            La información proporcionada en este sitio web tiene fines
                            informativos y no sustituye la consulta médica profesional. Las
                            citas agendadas a través de este sitio están sujetas a disponibilidad
                            y confirmación.
                        </p>
                    </section>

                    <section>
                        <h2 className="text-xl font-extrabold text-slate-900 mb-2">
                            3. Protección de Datos
                        </h2>
                        <p>
                            Sus datos personales se tratan conforme a la Ley 1581 de 2012 y el
                            Decreto 1377 de 2013, como explica la{" "}
                            <Link href="/privacidad" className="font-bold text-indigo-700 underline underline-offset-2 hover:text-indigo-900">
                                Política de Tratamiento de la Información
                            </Link>
                            . Allí encontrará qué datos recogemos, para qué los usamos y cómo
                            ejercer sus derechos.
                        </p>
                    </section>

                    <section>
                        <h2 className="text-xl font-extrabold text-slate-900 mb-2">
                            4. Cancelación de Citas
                        </h2>
                        <p>
                            Si no puede asistir o necesita cambiar su cita, comuníquese con el
                            consultorio lo antes posible, idealmente con 24 horas de anticipación,
                            para liberar el espacio para otro paciente.
                        </p>
                    </section>

                    <section>
                        <h2 className="text-xl font-extrabold text-slate-900 mb-2">
                            5. Contacto
                        </h2>
                        <p>
                            Para cualquier consulta sobre estos términos, comuníquese con el
                            consultorio en Rovira, Tolima. Los datos de contacto están en la{" "}
                            <Link href="/privacidad#responsable" className="font-bold text-indigo-700 underline underline-offset-2 hover:text-indigo-900">
                                sección «Responsable del tratamiento»
                            </Link>{" "}
                            de la política de privacidad.
                        </p>
                    </section>
                </div>
            </div>
        </div>
    );
}

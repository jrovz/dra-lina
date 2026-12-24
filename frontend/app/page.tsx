import Link from "next/link";
import { fetchDoctors, fetchServices } from "@/lib/api";
import type { Doctor, Service } from "@/lib/types";
import { formatPrice } from "@/lib/format";
import NextSlotCard from "@/components/public/NextSlotCard";
import UltrasoundFan from "@/components/public/UltrasoundFan";
import DoctorCard from "@/components/public/DoctorCard";
import { AnimatedSection, StaggerContainer, StaggerItem } from "@/components/animations/AnimatedSection";

// La trayectoria es una secuencia real en el tiempo: por eso se presenta como línea de tiempo.
const TRAYECTORIA = [
    { when: "1996", text: "Me gradué como Médico y Cirujano en la Universidad Tecnológica de Pereira. Hice mi año de servicio social obligatorio en Mistrató, Risaralda." },
    { when: "Rovira", text: "Con mi esposo y nuestros hijos nos radicamos en Rovira, Tolima. Trabajé como médico general en el Hospital de Rovira." },
    { when: "2005", text: "Especialización en Gerencia de Servicios de Salud, Universidad Cooperativa de Colombia, sede Ibagué." },
    { when: "2009", text: "Especialización en Salud Familiar, Fundación Universitaria del Área Andina (Bogotá). Allí aprendí a usar la ecografía como herramienta de la atención primaria." },
    { when: "12 años", text: "Médico del Hospital San Vicente de Rovira, donde realicé ecografías como parte de mi trabajo." },
    { when: "2024–2025", text: "Médico de un equipo básico de salud y luego coordinadora de los equipos básicos del municipio, sin dejar mi práctica particular." },
    { when: "Hoy", text: "Atiendo consulta médica y estudios de ecografía clínica en mi consultorio de Rovira, como máster en Ecografía Clínica." },
];

// Se pide a la API en cada visita: estática, los médicos y servicios quedarían fijos con los que había al compilar
export const dynamic = "force-dynamic";

export default async function HomePage() {
    let doctors: Doctor[] = [];
    let services: Service[] = [];

    try {
        const [docRes, svcRes] = await Promise.all([fetchDoctors(), fetchServices()]);
        doctors = docRes.data;
        services = svcRes.data;
    } catch {
        /* API no disponible: se muestra sin datos */
    }

    return (
        <>
            {/* Portada */}
            <section className="pt-28 pb-16 md:pt-32 md:pb-24">
                <div className="mx-auto max-w-6xl px-5 sm:px-6 grid items-center gap-12 lg:grid-cols-[1.1fr_0.9fr]">
                    <AnimatedSection delay={0.05}>
                        <h1 className="text-[2.5rem] leading-[1.08] sm:text-6xl font-extrabold tracking-tight text-slate-900 text-balance">
                            Medicina general, salud familiar y ecografía en Rovira
                        </h1>
                        <p className="mt-6 max-w-xl text-lg text-slate-600">
                            Soy la Dra. Lina María Valencia Arias, médico general, especialista en Salud Familiar
                            y máster en Ecografía Clínica. Atiendo a familias de Rovira y el Tolima, con la
                            ecografía como apoyo en la consulta.
                        </p>
                        <AnimatedSection delay={0.25} className="mt-8 max-w-xl">
                            <NextSlotCard />
                        </AnimatedSection>
                    </AnimatedSection>

                    <AnimatedSection delay={0.35} direction="none" className="relative mx-auto w-full max-w-xs sm:max-w-sm lg:max-w-none">
                        <UltrasoundFan className="w-full h-auto" />
                        <dl className="mt-4 grid grid-cols-2 gap-4 text-center">
                            <div>
                                <dt className="text-sm text-slate-600">Práctica médica</dt>
                                <dd className="text-lg font-bold text-slate-900">Más de 25 años</dd>
                            </div>
                            <div>
                                <dt className="text-sm text-slate-600">Ecografía clínica</dt>
                                <dd className="text-lg font-bold text-slate-900">Máster</dd>
                            </div>
                        </dl>
                    </AnimatedSection>
                </div>
            </section>

            {/* Servicios */}
            {services.length > 0 && (
                <section aria-labelledby="servicios" className="bg-slate-50 border-y border-slate-200 py-16 md:py-20">
                    <div className="mx-auto max-w-6xl px-5 sm:px-6 grid gap-10 lg:grid-cols-[1fr_2fr]">
                        <AnimatedSection>
                            <h2 id="servicios" className="text-3xl font-extrabold tracking-tight text-slate-900">Servicios</h2>
                            <p className="mt-3 max-w-sm text-slate-600">
                                Duración y valor de cada consulta. Puedes reservar en línea en pocos pasos.
                            </p>
                        </AnimatedSection>
                        <StaggerContainer as="ul" className="divide-y divide-slate-200 rounded-2xl border border-slate-200 bg-white">
                            {services.map((svc) => (
                                <StaggerItem as="li" key={svc.id} className="flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between">
                                    <div>
                                        <h3 className="text-lg font-bold text-slate-900">{svc.name}</h3>
                                        <p className="text-slate-600">
                                            {svc.duration_minutes} minutos — {formatPrice(svc.price)}
                                        </p>
                                    </div>
                                    <Link href={`/reservar?service=${svc.id}`}
                                        className="inline-flex shrink-0 items-center justify-center min-h-11 px-5 rounded-full border border-indigo-200 text-indigo-700 font-bold hover:bg-indigo-50 transition-colors">
                                        Agendar<span className="sr-only"> {svc.name}</span>
                                    </Link>
                                </StaggerItem>
                            ))}
                        </StaggerContainer>
                    </div>
                </section>
            )}

            {/* Trayectoria */}
            <section aria-labelledby="trayectoria" className="py-16 md:py-24">
                <div className="mx-auto max-w-6xl px-5 sm:px-6 grid gap-10 lg:grid-cols-[1fr_2fr]">
                    <AnimatedSection>
                        <h2 id="trayectoria" className="text-3xl font-extrabold tracking-tight text-slate-900">Mi trayectoria</h2>
                        <p className="mt-3 max-w-sm text-slate-600">
                            Esposa, madre de tres hijos y convencida de que el ultrasonido es el presente
                            y el futuro de la medicina.
                        </p>
                    </AnimatedSection>
                    <StaggerContainer as="ol" className="relative border-l-2 border-indigo-100 pl-8 space-y-8">
                        {TRAYECTORIA.map((item) => (
                            <StaggerItem as="li" key={item.when} className="relative">
                                <span aria-hidden="true" className="absolute -left-[2.45rem] top-1.5 h-3.5 w-3.5 rounded-full border-2 border-white bg-indigo-600 ring-2 ring-indigo-100" />
                                <p className="text-sm font-bold text-indigo-700">{item.when}</p>
                                <p className="mt-1 max-w-prose text-slate-700">{item.text}</p>
                            </StaggerItem>
                        ))}
                    </StaggerContainer>
                </div>
            </section>

            {/* Equipo */}
            {doctors.length > 0 && (
                <section aria-labelledby="equipo" className="bg-slate-50 border-y border-slate-200 py-16 md:py-20">
                    <div className="mx-auto max-w-6xl px-5 sm:px-6">
                        <AnimatedSection>
                            <h2 id="equipo" className="text-3xl font-extrabold tracking-tight text-slate-900">Quién te atiende</h2>
                        </AnimatedSection>
                        <StaggerContainer as="ul" className="mt-8 grid gap-6 md:grid-cols-2">
                            {doctors.map((doc) => (
                                <StaggerItem as="li" key={doc.id}><DoctorCard doctor={doc} /></StaggerItem>
                            ))}
                        </StaggerContainer>
                    </div>
                </section>
            )}

            {/* Cierre */}
            <section className="py-16 md:py-20">
                <AnimatedSection className="mx-auto max-w-3xl px-5 sm:px-6 text-center">
                    <h2 className="text-3xl font-extrabold tracking-tight text-slate-900">¿Necesitas una consulta?</h2>
                    <p className="mt-3 text-lg text-slate-600">
                        Elige el servicio, el día y la hora. La cita queda pendiente hasta que el consultorio la confirme.
                    </p>
                    <Link href="/reservar"
                        className="mt-8 inline-flex items-center justify-center min-h-12 px-8 rounded-full bg-gradient-to-r from-indigo-600 to-violet-600 text-white text-lg font-bold hover:from-indigo-700 hover:to-violet-700 transition-colors">
                        Agendar cita
                    </Link>
                </AnimatedSection>
            </section>
        </>
    );
}

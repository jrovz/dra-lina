import { fetchDoctors } from "@/lib/api";
import DoctorCard from "@/components/public/DoctorCard";
import { StaggerContainer, StaggerItem } from "@/components/animations/AnimatedSection";
import type { Doctor } from "@/lib/types";

export const metadata = {
    title: "Médicos",
    description: "Conoce al equipo médico del consultorio de la Dra. Lina en Rovira, Tolima.",
};

// Se pide a la API en cada visita: estática, la lista quedaría fija con los médicos que había al compilar
export const dynamic = "force-dynamic";

export default async function DoctoresPage() {
    let doctors: Doctor[] = [];

    try {
        const res = await fetchDoctors();
        doctors = res.data;
    } catch { /* API unavailable */ }

    return (
        <div className="pt-28 pb-16 md:pt-32 md:pb-24">
            <div className="mx-auto max-w-6xl px-5 sm:px-6">
                <h1 className="text-4xl font-extrabold tracking-tight text-slate-900">Médicos</h1>
                <p className="mt-3 max-w-2xl text-lg text-slate-600">
                    Quiénes atienden en el consultorio y en qué se especializan.
                </p>

                {doctors.length > 0 ? (
                    <StaggerContainer as="ul" className="mt-10 grid gap-6 md:grid-cols-2">
                        {doctors.map((doc) => (
                            <StaggerItem as="li" key={doc.id}><DoctorCard doctor={doc} headingLevel="h2" /></StaggerItem>
                        ))}
                    </StaggerContainer>
                ) : (
                    <p className="mt-12 text-slate-600">Todavía no hay médicos registrados.</p>
                )}
            </div>
        </div>
    );
}

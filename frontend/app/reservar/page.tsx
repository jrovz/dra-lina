import { Suspense } from "react";
import BookingWizard from "@/components/public/BookingWizard";

export const metadata = {
    title: "Agendar cita",
    description: "Reserva tu cita médica con la Dra. Lina María Valencia Arias en Rovira, Tolima.",
};

export default function ReservarPage() {
    return (
        <div className="bg-slate-50 pt-28 pb-16 md:pt-32 md:pb-24">
            <div className="mx-auto max-w-2xl px-5 sm:px-6">
                <h1 className="text-4xl font-extrabold tracking-tight text-slate-900">Agendar cita</h1>
                <p className="mt-3 text-lg text-slate-600">
                    Cinco pasos: servicio, médico, día y hora, tus datos y confirmación.
                </p>
                <div className="mt-8">
                    <Suspense fallback={<p className="text-slate-600">Cargando la agenda…</p>}>
                        <BookingWizard />
                    </Suspense>
                </div>
            </div>
        </div>
    );
}

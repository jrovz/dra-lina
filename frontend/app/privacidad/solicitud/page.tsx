import DataRequestForm from "@/components/public/DataRequestForm";

export const metadata = {
    title: "Solicitud sobre tus datos personales",
    description: "Consulta, corrige o elimina tus datos personales, o revoca tu autorización (Ley 1581 de 2012).",
};

export default function DataRequestPage() {
    return (
        <div className="bg-slate-50 pt-28 pb-16 md:pt-32 md:pb-24">
            <div className="mx-auto max-w-2xl px-5 sm:px-6">
                <h1 className="text-4xl font-extrabold tracking-tight text-slate-900">Tus datos personales</h1>
                <p className="mt-3 text-lg text-slate-600">
                    Puedes pedirnos conocer, corregir o eliminar los datos que tenemos sobre ti o sobre un menor que
                    representas, o revocar tu autorización. Te daremos un número de radicado y te responderemos
                    dentro del plazo que fija la ley.
                </p>
                <div className="mt-8">
                    <DataRequestForm />
                </div>
            </div>
        </div>
    );
}

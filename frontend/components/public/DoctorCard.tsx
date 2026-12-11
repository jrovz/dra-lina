import Link from "next/link";
import type { Doctor } from "@/lib/types";

/** Ficha de un médico. `headingLevel` permite mantener la jerarquía de títulos de cada página. */
export default function DoctorCard({ doctor, headingLevel = "h3" }: { doctor: Doctor; headingLevel?: "h2" | "h3" }) {
    const Heading = headingLevel;
    const initial = doctor.name.replace(/^Dra?\.\s*/, "").charAt(0);
    return (
        <article className="flex h-full gap-5 rounded-2xl border border-slate-200 bg-white p-6">
            <span aria-hidden="true" className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-indigo-50 text-xl font-extrabold text-indigo-700">
                {initial}
            </span>
            <div>
                <Heading className="text-lg font-bold text-slate-900">{doctor.name}</Heading>
                <p className="font-medium text-indigo-700">{doctor.specialty}</p>
                {doctor.bio && <p className="mt-2 text-slate-600">{doctor.bio}</p>}
                <Link href={`/reservar?doctor=${doctor.id}`}
                    className="mt-3 inline-flex items-center min-h-11 font-bold text-indigo-700 underline-offset-4 hover:underline">
                    Agendar con {doctor.name}
                </Link>
            </div>
        </article>
    );
}

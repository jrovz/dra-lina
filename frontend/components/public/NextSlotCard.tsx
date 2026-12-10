"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { fetchNextSlot } from "@/lib/api";
import { formatLongDate, formatTime } from "@/lib/format";

/** Próxima hora libre real, reservable con un toque (prellena el asistente). */
export default function NextSlotCard() {
    const { data, isLoading, isError } = useQuery({
        queryKey: ["next-slot"],
        queryFn: fetchNextSlot,
        staleTime: 60_000,
    });
    const slot = data?.data;

    const bookHref = slot
        ? `/reservar?${new URLSearchParams({
              doctor: String(slot.doctor_id),
              service: String(slot.service_id),
              date: slot.date,
              time: slot.time,
          })}`
        : "/reservar";

    return (
        <section aria-labelledby="proxima-hora" className="rounded-2xl border border-slate-200 bg-white p-5 sm:p-6 shadow-sm">
            <h2 id="proxima-hora" className="text-sm font-bold text-indigo-700">Próxima hora disponible</h2>

            <div aria-live="polite" className="mt-2 min-h-[3.5rem]">
                {isLoading ? (
                    <p className="text-slate-600">Buscando la próxima hora libre…</p>
                ) : slot ? (
                    <>
                        <p className="text-2xl font-extrabold text-slate-900 first-letter:uppercase">
                            {formatLongDate(slot.date)}, {formatTime(slot.time)}
                        </p>
                        <p className="mt-1 text-slate-600">
                            {slot.service_name} con {slot.doctor_name}
                        </p>
                    </>
                ) : (
                    <p className="text-slate-700">
                        {isError
                            ? "No pudimos consultar la agenda ahora mismo."
                            : "No hay horas libres en los próximos 30 días."}{" "}
                        Elige otra fecha en la agenda.
                    </p>
                )}
            </div>

            <div className="mt-5 flex flex-wrap gap-3">
                <Link href={bookHref}
                    className="inline-flex items-center justify-center min-h-12 px-6 rounded-full bg-gradient-to-r from-indigo-600 to-violet-600 text-white font-bold hover:from-indigo-700 hover:to-violet-700 transition-colors">
                    {slot ? "Reservar esta hora" : "Ver la agenda"}
                </Link>
                {slot && (
                    <Link href="/reservar"
                        className="inline-flex items-center justify-center min-h-12 px-5 rounded-full text-indigo-700 font-bold hover:bg-indigo-50 transition-colors">
                        Elegir otra hora
                    </Link>
                )}
            </div>
        </section>
    );
}

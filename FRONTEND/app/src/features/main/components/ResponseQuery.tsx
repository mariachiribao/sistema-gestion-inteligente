"use client";

import { Boton } from "../../../components/Boton";

interface ResponseQueryProps {
    activity?: string;
    location?: string;
    onConfirmar?: () => void | Promise<void>;
    confirmando?: boolean;
}

function formatearUbicacion(dir?: string): string {
    if (!dir) return "No especificada";
    const limpia = dir.trim();
    if (!limpia) return "No especificada";

    const base =
        limpia === limpia.toUpperCase()
            ? limpia.toLowerCase().replace(/(^|\s)\S/g, (l) => l.toUpperCase())
            : limpia;

    // Acomoda formatos tipo "Corrientes Av. 2500" -> "Av. Corrientes 2500"
    return base.replace(/^(.+?)\s+(Av\.?|Avenida|Avda\.?)\s+(\d+.*)$/i, "Av. $1 $3");
}

export default function ResponseQuery({
    activity,
    location,
    onConfirmar,
    confirmando = false,
}: ResponseQueryProps) {
    const ubicacionFormateada = formatearUbicacion(location);

    return (
        <section className="mt-4 w-full rounded-2xl border border-slate-200/90 bg-white p-5 sm:p-6 shadow-md text-left">
            <div className="flex items-start gap-3.5">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600 font-bold">
                    ★
                </div>

                <div className="min-w-0 flex-1">
                    <p className="type-label-eyebrow uppercase tracking-[0.12em] text-emerald-700">
                        RESULTADO DE INTERPRETACIÓN
                    </p>
                    <h3 className="mt-0.5 type-heading-section text-slate-900">
                        Esto entendimos de tu consulta
                    </h3>
                    <p className="mt-1 type-body-secondary text-slate-500">
                        Antes de avanzar, revisá si interpretamos correctamente el texto.
                    </p>
                </div>
            </div>

            <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="rounded-xl bg-slate-50 border border-slate-200/70 px-4 py-3 text-center">
                    <p className="type-label-field uppercase tracking-wider text-slate-500">
                        ACTIVIDAD MENCIONADA
                    </p>
                    <p className="mt-1 type-body-primary font-semibold text-slate-900">
                        {activity || "No especificada"}
                    </p>
                </div>

                <div className="rounded-xl bg-slate-50 border border-slate-200/70 px-4 py-3 text-center">
                    <p className="type-label-field uppercase tracking-wider text-slate-500">
                        UBICACIÓN MENCIONADA
                    </p>
                    <p className="mt-1 type-body-primary font-semibold text-slate-900">
                        {ubicacionFormateada}
                    </p>
                </div>
            </div>

            {onConfirmar && (
                <div className="mt-5 flex justify-end">
                    <Boton
                        type="button"
                        variante="primario"
                        disabled={confirmando}
                        cargando={confirmando}
                        textoCargando="Confirmando..."
                        onClick={() => void onConfirmar()}
                    >
                        Confirmar y ver recorrido
                    </Boton>
                </div>
            )}
        </section>
    );
}
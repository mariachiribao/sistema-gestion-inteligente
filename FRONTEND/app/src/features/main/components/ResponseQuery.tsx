"use client";

interface ResponseQueryProps {
    activity?: string;
    location?: string;
    onConfirmar?: () => void | Promise<void>;
    confirmando?: boolean;
}

export default function ResponseQuery({
    activity,
    location,
    onConfirmar,
    confirmando = false,
}: ResponseQueryProps) {
    return (
        <section className="mt-4 w-full rounded-2xl border border-slate-200/90 bg-white p-5 sm:p-6 shadow-md text-left">
            <div className="flex items-start gap-3.5">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-emerald-50 text-emerald-600 font-bold">
                    ★
                </div>

                <div className="min-w-0 flex-1">
                    <p className="text-[11px] font-bold uppercase tracking-[0.12em] text-emerald-700">
                        RESULTADO DE INTERPRETACIÓN
                    </p>
                    <h3 className="mt-0.5 text-lg sm:text-xl font-bold text-slate-900">
                        Esto entendimos de tu consulta
                    </h3>
                    <p className="mt-1 text-xs sm:text-sm text-slate-500">
                        Antes de avanzar, revisá si interpretamos correctamente el texto.
                    </p>
                </div>
            </div>

            <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="rounded-xl bg-slate-50 border border-slate-200/70 px-4 py-3 text-center">
                    <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                        ACTIVIDAD MENCIONADA
                    </p>
                    <p className="mt-1 text-sm font-semibold text-slate-900">
                        {activity || "No especificada"}
                    </p>
                </div>

                <div className="rounded-xl bg-slate-50 border border-slate-200/70 px-4 py-3 text-center">
                    <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
                        UBICACIÓN MENCIONADA
                    </p>
                    <p className="mt-1 text-sm font-semibold text-slate-900">
                        {location || "No especificada"}
                    </p>
                </div>
            </div>

            {onConfirmar && (
                <div className="mt-5 flex justify-end">
                    <button
                        type="button"
                        disabled={confirmando}
                        onClick={() => void onConfirmar()}
                        className="inline-flex items-center justify-center gap-2 rounded-xl bg-[#0D2B45] px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-[#153D61] disabled:cursor-not-allowed disabled:opacity-60 cursor-pointer"
                    >
                        {confirmando ? "Confirmando..." : "Confirmar y ver recorrido"}
                    </button>
                </div>
            )}
        </section>
    );
}
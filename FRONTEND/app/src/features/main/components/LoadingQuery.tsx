
"use client";

interface LoadingQuery {
    eyebrow?: string;
    title?: string;
    description?: string;
    steps?: string[];
}

export default function LoadingQuery({
    eyebrow = "INTERPRETANDO TU CONSULTA",
    title = "Estamos organizando tu consulta...",
    description = "Estamos identificando la actividad y la ubicación mencionadas para preparar la orientación.",
    steps = [
        "Leer tu consulta",
        "Detectar datos",
        "Preparar orientación",
    ],
}: LoadingQuery) {
    return (
        <div className="relative overflow-hidden rounded-2xl mt-6  bg-gradient-to-br from-white to-blue-50 px-6 py-6 shadow-xl ">

            {/* Borde superior */}
            <div className="absolute left-0 top-0 h-[4px] w-full bg-gradient-to-r from-[#346ED4] to-[#11B5A5]" />

            {/* Header */}
            <div className="flex items-center gap-4">
                {/* Spinner */}
                <div className="flex h-[42px] w-[42px] shrink-0 items-center justify-center rounded-xl bg-[#E6EFFD]">
                    <div className="h-5 w-5 animate-spin rounded-full border-2 border-dotted border-[#315EB4]" />
                </div>

                <div className="flex flex-col items-start min-w-0">
                    <p className="text-xs font-bold tracking-wide text-[#3B6EA4]">
                        {eyebrow}
                    </p>

                    <h2 className="mt-1 font-archivo text-[23px] font-semibold leading-tight text-[#17364C] text-slate-900">
                        {title}
                    </h2>
                </div>
            </div>

            {/* Description */}
            <p className="mt-7 text-[15px] leading-relaxed text-[#546F82] text-slate-600">
                {description}
            </p>

            {/* Steps */}
            <div className="mt-7 grid grid-cols-1 gap-3 sm:grid-cols-3">
                {steps.map((step, index) => (
                    <div
                        key={index}
                        className="flex min-h-[53px] items-center rounded-xl bg-[#ECF3FB] px-3"
                    >
                        <p className="text-sm font-medium text-[#3A6E97]">
                            {index + 1} · {step}
                        </p>
                    </div>
                ))}
            </div>

        </div>
    );
}

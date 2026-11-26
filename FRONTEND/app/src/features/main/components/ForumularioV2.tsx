"use client";

import { useEffect, useRef, useState } from "react";
import { useConsulta } from "../../consulta/use-consulta";
import AnimatedVisibility from "./AnimatedVisibility";
import LoadingQuery from "./LoadingQuery";
import ResponseQuery from "./ResponseQuery";
import { QueryErrorCard } from "./QueryErrorCard";

export function FormularioConsulta2() {
    const {
        texto,
        cargando,
        error,
        replyText,
        setTexto,
        consultar,
        seleccionarOpcionActividad,
        confirmarConsulta,
        pendiente,
        volverAConsulta,
        opcionesActividad,
    } = useConsulta();

    const textareaRef = useRef<HTMLTextAreaElement | null>(null);
    const [mostrarResponse, setMostrarResponse] = useState(false);

    const hayAclaracionActiva =
        !cargando &&
        !error &&
        pendiente == null &&
        (Boolean(replyText) || opcionesActividad.length > 0);

    useEffect(() => {
        if (cargando || error) {
            setMostrarResponse(false);
            return;
        }

        if (pendiente != null) {
            const timer = setTimeout(() => {
                setMostrarResponse(true);
            }, 600);

            return () => clearTimeout(timer);
        }

        setMostrarResponse(false);
    }, [cargando, error, pendiente]);

    function handleFocusInput() {
        textareaRef.current?.focus();
        textareaRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
    }

    async function handleSeleccionarOpcion(opcion: {
        label: string;
        code?: string;
        optionId?: string;
    }) {
        await seleccionarOpcionActividad(opcion);
    }

    async function handleRetry() {
        await consultar();
    }

    function handleReset() {
        setTexto("");
        volverAConsulta();
        handleFocusInput();
    }

    return (
        <div className="group relative w-full min-h-[450px] max-w-2xl mx-auto">
            {/* Halo */}
            <div
                className="pointer-events-none absolute -inset-3 md:-inset-4 rounded-3xl opacity-50 md:opacity-60 blur-xl md:blur-2xl"
                style={{
                    background: "linear-gradient(90deg, #20CAB9 0%, #7992FF 55%, #D3A3FF 100%)",
                }}
            />

            <section className="w-[100%] relative z-10 flex flex-col min-w-0 gap-4 p-4 sm:p-5 md:p-6 bg-white rounded-2xl shadow-[0_0_20px_10px_rgba(255,255,255,0.4)]">
                <form onSubmit={consultar} className="flex flex-col gap-3">
                    <div className="flex w-full flex-col gap-2">
                        <header className="flex flex-col sm:flex-row sm:justify-between sm:items-center gap-1 sm:gap-0">
                            <span className="font-semibold text-base sm:text-[17px] md:text-[18px] text-[#102A3A]">
                                {hayAclaracionActiva
                                    ? "Completá o aclarás los detalles"
                                    : "¿Qué querés hacer?"}
                            </span>
                            <span className="font-normal text-xs sm:text-[13px] text-[#5B7284]">
                                Podés escribirlo con tus palabras
                            </span>
                        </header>

                        <main>
                            <textarea
                                ref={textareaRef}
                                className={`w-full text-base sm:text-lg md:text-xl lg:text-[22px] min-h-[84px] md:min-h-[84px] rounded-lg border bg-white px-3 py-2.5 text-zinc-900 transition-colors focus:outline-none focus:ring-2 resize-y ${error
                                        ? "border-red-500 focus:ring-red-200"
                                        : hayAclaracionActiva
                                            ? "border-[#2F4894]/50 focus:border-[#2F4894] focus:ring-[#2F4894]/20"
                                            : "border-zinc-300 focus:border-link focus:ring-link/30"
                                    }`}
                                value={texto}
                                rows={1}
                                onChange={(event) => setTexto(event.target.value)}
                                disabled={cargando}
                                placeholder={
                                    hayAclaracionActiva
                                        ? "Escribí tu respuesta o aclaración..."
                                        : "Ej.: Quiero abrir una cafetería en Av. Corrientes 2500"
                                }
                            />
                        </main>

                        <footer className="flex flex-col-reverse sm:flex-row sm:justify-between sm:items-center gap-3 sm:gap-4">
                            <span className="text-[#586C7B] text-xs sm:text-[13px] text-center sm:text-left leading-snug">
                                La orientación muestra sus fuentes y señala cuando falta información.
                            </span>

                            <div className="flex items-center gap-2 w-full sm:w-auto">                                
                                <button
                                    type="submit"
                                    disabled={cargando || !texto.trim()}
                                    className="flex flex-1 sm:flex-initial items-center justify-center gap-2 min-w-[120px] rounded-lg px-4 py-2.5 font-semibold text-white bg-button transition-colors hover:bg-button/95 disabled:opacity-80 disabled:cursor-default cursor-pointer"
                                >
                                    {cargando ? (
                                        <>
                                            <svg className="h-4 w-4 animate-spin text-white" viewBox="0 0 24 24" fill="none">
                                                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                                                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
                                            </svg>
                                            <span>Buscando...</span>
                                        </>
                                    ) : hayAclaracionActiva ? (
                                        "Enviar"
                                    ) : (
                                        "Consultar"
                                    )}
                                </button>
                            </div>
                        </footer>
                    </div>
                </form>

                {/* Respuesta / pregunta de aclaración de la IA */}
                {!cargando && !error && replyText && (
                    <div className="rounded-xl border border-[#2F4894]/20 bg-[#F4F7FC] p-3.5 text-left">
                        <p className="text-[11px] font-bold uppercase tracking-wider text-[#2F4894] mb-1">
                            Orientación IA
                        </p>
                        <p className="text-xs sm:text-sm leading-relaxed text-[#102A3A]">
                            {replyText}
                        </p>
                    </div>
                )}

                {/* Opciones rápidas devueltas por el backend para aclarar */}
                {hayAclaracionActiva && opcionesActividad.length > 0 && (
                    <div className="rounded-xl border border-slate-200 bg-slate-50/80 p-3.5 text-left">
                        <p className="text-xs font-semibold text-[#102A3A] mb-2.5">
                            Elegí una opción o escribí tu respuesta arriba:
                        </p>
                        <div className="flex flex-wrap gap-2">
                            {opcionesActividad.map((opcion) => (
                                <button
                                    key={`${opcion.optionId ?? opcion.code ?? ""}-${opcion.label}`}
                                    type="button"
                                    disabled={cargando}
                                    onClick={() => handleSeleccionarOpcion(opcion)}
                                    className="rounded-lg border border-[#2F4894]/30 bg-white px-3 py-1.5 text-xs font-medium text-[#2F4894] shadow-2xs transition-colors hover:bg-[#2F4894] hover:text-white disabled:opacity-50 cursor-pointer"
                                >
                                    {opcion.label}
                                </button>
                            ))}
                        </div>
                    </div>
                )}

                {/* Solo errores reales */}
                {!cargando && error && (
                    <QueryErrorCard
                        error={error}
                        onFocusInput={handleFocusInput}
                        onRetry={handleRetry}
                        onReset={handleReset}
                    />
                )}
            </section>

            <AnimatedVisibility show={cargando}>
                <LoadingQuery />
            </AnimatedVisibility>

            {!cargando && !error && pendiente != null && (
                <AnimatedVisibility show={mostrarResponse}>
                    <ResponseQuery
                        activity={pendiente.activity}
                        location={pendiente.address}
                        onConfirmar={() => void confirmarConsulta()}
                        confirmando={cargando}
                    />
                </AnimatedVisibility>
            )}
        </div>
    );
}
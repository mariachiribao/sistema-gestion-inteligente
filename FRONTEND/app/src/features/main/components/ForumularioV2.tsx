"use client";

import { useRef } from "react";
import { useConsulta } from "../../consulta/use-consulta";
import AnimatedVisibility from "./AnimatedVisibility";
import LoadingQuery from "./LoadingQuery";
import ResponseQuery from "./ResponseQuery";
import { QueryErrorCard } from "./QueryErrorCard";
import { FaltaUbicacion } from "./FaltaUbicacion";
import { CitasRespuesta } from "../../chat/CitasRespuesta";

/**
 * Hero (diseño UXUI, 5 estados):
 *  A idle · B consultando · C "Esto entendimos" · D falta ubicación + "Ver mapa" · E campo vacío.
 * Las aclaraciones usan las tarjetas de los 7 estados de respuesta, elegidas por el estado
 * del backend (`missing`, `reply.kind`, `address_not_found`, error HTTP), no por palabras clave.
 */
export function FormularioConsulta2() {
    const {
        texto,
        cargando,
        setTexto,
        consultar,
        seleccionarOpcionActividad,
        confirmarConsulta,
        pendiente,
        opcionesActividad,
        vistaHero,
        variante,
        error,
        reintentarEn,
        chat,
        replyText,
        nuevaConsulta,
    } = useConsulta();

    const textareaRef = useRef<HTMLTextAreaElement | null>(null);

    const enConversacion = Boolean(chat);
    const campoVacio = vistaHero === "error" && variante === "campo_vacio";

    function handleFocusInput() {
        textareaRef.current?.focus();
        textareaRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
    }

    function handleReset() {
        nuevaConsulta();
        handleFocusInput();
    }

    // Mientras la IA no pudo responder por cuota, no se reintenta antes de lo que pide el backend.
    const bloqueado = cargando || Boolean(reintentarEn);

    return (
        <div className="group relative w-full min-h-[450px] max-w-2xl mx-auto">
            <div
                className="pointer-events-none absolute -inset-3 md:-inset-4 rounded-3xl opacity-50 md:opacity-60 blur-xl md:blur-2xl"
                style={{ background: "linear-gradient(90deg, #20CAB9 0%, #7992FF 55%, #D3A3FF 100%)" }}
            />

            <section className="w-[100%] relative z-10 flex flex-col min-w-0 gap-4 p-4 sm:p-5 md:p-6 bg-white rounded-2xl shadow-[0_0_20px_10px_rgba(255,255,255,0.4)]">
                <form onSubmit={consultar} className="flex flex-col gap-3" noValidate>
                    <div className="flex w-full flex-col gap-2">
                        <header className="flex flex-col sm:flex-row sm:justify-between sm:items-center gap-1 sm:gap-0">
                            <label htmlFor="consulta-texto" className="font-semibold text-base sm:text-[17px] md:text-[18px] text-[#102A3A]">
                                {enConversacion ? "Seguí la conversación" : "¿Qué querés hacer y dónde?"}
                            </label>
                            <span className="font-normal text-xs sm:text-[13px] text-[#5B7284]">
                                Podés escribirlo con tus palabras
                            </span>
                        </header>

                        <textarea
                            id="consulta-texto"
                            ref={textareaRef}
                            aria-invalid={campoVacio}
                            className={`w-full text-base sm:text-lg md:text-xl lg:text-[22px] min-h-[84px] rounded-lg border bg-white px-3 py-2.5 text-zinc-900 transition-colors focus:outline-none focus:ring-2 resize-y ${campoVacio
                                ? "border-red-500 focus:ring-red-200"
                                : enConversacion
                                    ? "border-[#2F4894]/50 focus:border-[#2F4894] focus:ring-[#2F4894]/20"
                                    : "border-zinc-300 focus:border-link focus:ring-link/30"
                                }`}
                            value={texto}
                            rows={1}
                            onChange={(event) => setTexto(event.target.value)}
                            onKeyDown={(event) => {
                                if (event.key === "Enter" && !event.shiftKey) {
                                    event.preventDefault();
                                    if (!bloqueado) void consultar();
                                }
                            }}
                            disabled={cargando}
                            maxLength={1000}
                            placeholder={
                                enConversacion
                                    ? "Escribí tu respuesta o una pregunta…"
                                    : "Ej.: Quiero abrir una cafetería en Av. Corrientes 2500"
                            }
                        />

                        <footer className="flex flex-col-reverse sm:flex-row sm:justify-between sm:items-center gap-3 sm:gap-4">
                            <span className="text-[#586C7B] text-xs sm:text-[13px] text-center sm:text-left leading-snug">
                                La orientación muestra sus fuentes y señala cuando falta información.
                            </span>

                            <div className="flex items-center gap-2 w-full sm:w-auto">
                                {enConversacion && (
                                    <button
                                        type="button"
                                        onClick={handleReset}
                                        disabled={cargando}
                                        className="rounded-lg px-3 py-2.5 text-sm font-medium text-[#2F4894] hover:bg-slate-100 disabled:opacity-60 cursor-pointer"
                                    >
                                        Nueva consulta
                                    </button>
                                )}
                                <button
                                    type="submit"
                                    disabled={bloqueado}
                                    className="flex flex-1 sm:flex-initial items-center justify-center gap-2 min-w-[120px] rounded-lg px-4 py-2.5 font-semibold text-white bg-button transition-colors hover:bg-button/95 disabled:opacity-80 disabled:cursor-default cursor-pointer"
                                >
                                    {cargando ? (
                                        <>
                                            <svg className="h-4 w-4 animate-spin text-white" viewBox="0 0 24 24" fill="none" aria-hidden>
                                                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                                                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
                                            </svg>
                                            <span>Consultando…</span>
                                        </>
                                    ) : reintentarEn ? (
                                        `Esperá ${reintentarEn} s`
                                    ) : enConversacion ? (
                                        "Enviar"
                                    ) : (
                                        "Consultar"
                                    )}
                                </button>
                            </div>
                        </footer>
                    </div>
                </form>

                {/* Avisos fijos del backend: siempre antes del texto de la IA. */}
                {!cargando && chat?.reply.notices?.map((n) => (
                    <p key={n.code} role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs sm:text-sm text-amber-900 text-left">
                        {n.text}
                    </p>
                ))}

                {/* Estados de respuesta del diseño (1–7): tarjeta + lo que respondió la IA. */}
                {!cargando && variante && vistaHero !== "falta_ubicacion" && (
                    <QueryErrorCard
                        error={vistaHero === "error" && variante !== "campo_vacio" ? error ?? replyText : null}
                        variant={variante}
                        onFocusInput={handleFocusInput}
                        onRetry={() => void consultar()}
                        onReset={handleReset}
                    />
                )}

                {!cargando && replyText && vistaHero !== "error" && vistaHero !== "falta_ubicacion" && (
                    <div className="rounded-xl border border-[#2F4894]/20 bg-[#F4F7FC] p-3.5 text-left">
                        <p className="text-[11px] font-bold uppercase tracking-wider text-[#2F4894] mb-1">
                            Orientación IA
                        </p>
                        <CitasRespuesta texto={replyText} citas={chat?.reply.citations ?? []} />
                    </div>
                )}

                {/* Opciones válidas del backend (p. ej. "con mesas" / "para llevar"); también se puede escribir. */}
                {!cargando && opcionesActividad.length > 0 && (
                    <div className="rounded-xl border border-slate-200 bg-slate-50/80 p-3.5 text-left">
                        <p className="text-xs font-semibold text-[#102A3A] mb-2.5">
                            Elegí una opción o escribí tu respuesta arriba:
                        </p>
                        <div className="flex flex-wrap gap-2">
                            {opcionesActividad.map((opcion) => (
                                <button
                                    key={opcion.optionId}
                                    type="button"
                                    disabled={bloqueado}
                                    onClick={() => void seleccionarOpcionActividad(opcion)}
                                    className="rounded-lg border border-[#2F4894]/30 bg-white px-3 py-1.5 text-xs font-medium text-[#2F4894] shadow-2xs transition-colors hover:bg-[#2F4894] hover:text-white disabled:opacity-50 cursor-pointer"
                                >
                                    {opcion.label}
                                </button>
                            ))}
                        </div>
                    </div>
                )}

                {!cargando && vistaHero === "falta_ubicacion" && (
                    <FaltaUbicacion texto={replyText} onEscribir={handleFocusInput} />
                )}
            </section>

            <AnimatedVisibility show={cargando && vistaHero === "cargando"}>
                <LoadingQuery />
            </AnimatedVisibility>

            {!cargando && pendiente != null && (
                <AnimatedVisibility show={vistaHero === "interpretacion"}>
                    <ResponseQuery
                        activity={pendiente.activity}
                        location={pendiente.address}
                        onConfirmar={() => confirmarConsulta()}
                        confirmando={cargando}
                    />
                </AnimatedVisibility>
            )}
        </div>
    );
}

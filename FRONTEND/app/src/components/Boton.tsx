"use client";

import React from "react";

export type BotonVariante = "primario" | "secundario";
export type BotonTamanio = "regular" | "compacto";

export interface BotonProps
    extends React.ButtonHTMLAttributes<HTMLButtonElement> {
    variante?: BotonVariante;
    tamanio?: BotonTamanio;
    cargando?: boolean;
    textoCargando?: string;
    children: React.ReactNode;
}

export function Boton({
    variante = "primario",
    tamanio = "regular",
    cargando = false,
    textoCargando = "Procesando...",
    disabled = false,
    type = "button",
    className = "",
    children,
    ...props
}: BotonProps) {
    const estaDeshabilitado = disabled || cargando;

    const dimensionesClasses =
        tamanio === "compacto"
            ? "rounded-lg px-3 py-1.5 text-xs font-medium leading-snug"
            : "rounded-[9px] px-7 py-3.5 text-[0.95rem] font-semibold leading-[1.25]";

    const baseClasses = [
        "box-border inline-flex items-center justify-center gap-2 shrink-0",
        dimensionesClasses,
        "whitespace-nowrap transition-[background,border-color,color] duration-180 ease-out",
        "focus:outline-none",
    ].join(" ");

    const primarioClasses = [
        "bg-[linear-gradient(90deg,#10354D_0%,#3E55B4_100%)] text-white border border-transparent",
        "hover:not-disabled:bg-[linear-gradient(90deg,#0C2F48_0%,#354DAC_100%)]",
        "focus-visible:bg-[linear-gradient(90deg,#10354D_0%,#3E55B4_100%)] focus-visible:border-[3px] focus-visible:border-[var(--interaction-focus,#2868A7)]",
        cargando
            ? "bg-[linear-gradient(90deg,#10354D_0%,#3E55B4_100%)] border border-transparent text-white cursor-wait"
            : "cursor-pointer",
    ].join(" ");

    const secundarioClasses = [
        "bg-[var(--surface-card,#FFFFFF)] text-[#10354D] border border-[var(--border-action,#B7CDE5)]",
        "hover:not-disabled:bg-[#F2F7FF] hover:not-disabled:border-[var(--border-action,#B7CDE5)]",
        "focus-visible:bg-[var(--surface-card,#FFFFFF)] focus-visible:border-[3px] focus-visible:border-[var(--interaction-focus,#2868A7)]",
        cargando
            ? "bg-[var(--surface-card,#FFFFFF)] border border-[var(--border-action,#B7CDE5)] text-[#10354D] cursor-wait"
            : "cursor-pointer",
    ].join(" ");

    const disabledClasses = estaDeshabilitado
        ? "disabled:bg-[var(--interaction-disabled-surface,#E8EEF5)] disabled:border disabled:border-transparent disabled:text-[#7A8B9E] disabled:cursor-not-allowed"
        : "";

    const varianteClasses =
        variante === "primario" ? primarioClasses : secundarioClasses;

    return (
        <button
            type={type}
            disabled={estaDeshabilitado}
            aria-busy={cargando}
            data-variante={variante}
            data-tamanio={tamanio}
            data-estado={
                cargando ? "loading" : estaDeshabilitado ? "disabled" : "default"
            }
            className={`${baseClasses} ${varianteClasses} ${disabledClasses} ${className}`.trim()}
            {...props}
        >
            {cargando ? (
                <>
                    <span
                        className="h-4 w-4 shrink-0 rounded-full border-2 border-current border-r-transparent animate-spin"
                        aria-hidden="true"
                    />
                    <span className="whitespace-nowrap">{textoCargando}</span>
                </>
            ) : (
                <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
                    {children}
                </span>
            )}
        </button>
    );
}
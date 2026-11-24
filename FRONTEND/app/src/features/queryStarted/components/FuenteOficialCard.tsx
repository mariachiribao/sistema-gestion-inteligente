"use client"

import React from "react"

export interface FuenteOficialCardProps {
  codigo: string
  rol: string
  titulo: string
  organismo: string
  textoBoton: string
  href?: string
  onClick?: () => void
  destacada?: boolean
}

export function FuenteOficialCard({
  codigo,
  rol,
  titulo,
  organismo,
  textoBoton,
  href,
  onClick,
  destacada = false,
}: FuenteOficialCardProps) {
  return (
    <article
      className={`flex h-fit flex-col justify-between rounded-2xl p-4 transition-colors sm:p-5 ${
        destacada
          ? "border border-[#5A9BE6] bg-[#F4F8FE]"
          : "border border-[#DCE6F2] bg-white"
      }`}
    >
      <div>
        <p
          className={`text-[10px] font-bold uppercase tracking-[0.08em] ${
            destacada ? "text-[#1D5FD6]" : "text-[#64748B]"
          }`}
        >
          {codigo} · {rol}
        </p>

        <h3 className="mt-2 text-base font-bold leading-snug tracking-tight text-[#0F172A] sm:text-lg">
          {titulo}
        </h3>

        <p className="mt-2 text-xs leading-relaxed text-[#64748B] sm:text-sm">
          {organismo}
        </p>
      </div>

      <div className="mt-5">
        {href ? (
          <a
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            onClick={onClick}
            className="inline-flex cursor-pointer items-center justify-center rounded-xl bg-[#0D2B45] px-4 py-2.5 text-xs font-semibold text-white transition-colors hover:bg-[#153D61] sm:px-5 sm:py-3 sm:text-sm"
          >
            {textoBoton}
          </a>
        ) : (
          <button
            type="button"
            onClick={onClick}
            className="inline-flex cursor-pointer items-center justify-center rounded-xl bg-[#0D2B45] px-4 py-2.5 text-xs font-semibold text-white transition-colors hover:bg-[#153D61] sm:px-5 sm:py-3 sm:text-sm"
          >
            {textoBoton}
          </button>
        )}
      </div>
    </article>
  )
}
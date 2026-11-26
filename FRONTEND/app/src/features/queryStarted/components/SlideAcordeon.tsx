"use client"

import React from "react"

interface SlideAcordeonProps {
  abierto: boolean
  children: React.ReactNode
  className?: string
  duracionMs?: number
}

export function SlideAcordeon({
  abierto,
  children,
  className = "",
  duracionMs = 300,
}: SlideAcordeonProps) {
  return (
    <div
      style={{
        transitionDuration: `${duracionMs}ms`,
      }}
      className={`grid transition-[grid-template-rows,opacity] ease-out ${
        abierto
          ? "grid-rows-[1fr] opacity-100"
          : "pointer-events-none grid-rows-[0fr] opacity-0"
      }`}
    >
      <div className={`min-h-0 overflow-hidden ${className}`}>
        {children}
      </div>
    </div>
  )
}
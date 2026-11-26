"use client"

import { useContext } from "react"
import { SimulacionContext } from "./simulacion-context"

export function useSimulacion() {
  const ctx = useContext(SimulacionContext)
  if (!ctx) {
    throw new Error("useSimulacion debe usarse dentro de un SimulacionProvider")
  }
  return ctx
}
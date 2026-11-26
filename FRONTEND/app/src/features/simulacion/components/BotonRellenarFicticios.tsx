"use client"

import React, { useState } from "react"
import { useSimulacion } from "../use-simulacion"
import { generarDatosFicticiosSolicitante } from "../dactos-fictision-solicitante"
import { Boton } from "../../../components/Boton"

export function BotonRellenarFicticios() {
  const { solicitante, guardarSolicitante, setErrorValidacion } = useSimulacion()
  const [indicePerfil, setIndicePerfil] = useState(0)

  function handleRellenar() {
    const datosFicticios = generarDatosFicticiosSolicitante(
      solicitante,
      indicePerfil
    )
    guardarSolicitante(datosFicticios)
    setErrorValidacion(null)
    setIndicePerfil((prev) => prev + 1)
  }

  return (
    <Boton
      type="button"
      variante="secundario"
      onClick={handleRellenar}
      title="Completa el formulario con datos de prueba"
      className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-dashed border-[#2868A7] bg-[#EAF4FB]/70 px-3 py-1.5 text-xs font-semibold text-[#035C80] transition-colors hover:bg-[#EAF4FB]"
    >
      <span>Rellenar datos ficticios</span>
    </Boton>
  )
}
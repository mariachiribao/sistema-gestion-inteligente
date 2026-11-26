"use client"

import { useState } from "react"
import { useConsulta } from "../../consulta/use-consulta"
import { MapLoader } from "../../mapa/components/MapLoader"

/**
 * Hero D (diseño UXUI): "FALTA UN DATO PARA ORIENTARTE · ¿Dónde querés realizar la actividad?"
 * La persona puede escribir la dirección o marcarla en el mapa. La dirección del mapa se envía al
 * chat como texto y la valida el backend con USIG, igual que si la hubiera escrito.
 */
export function FaltaUbicacion({ texto, onEscribir }: { texto: string | null; onEscribir: () => void }) {
  const { punto, ubicacionMapaModal, seleccionarUbicacionEnMapa, cerrarUbicacionMapaModal, usarUbicacionDelMapa, cargando } =
    useConsulta()
  const [mapaAbierto, setMapaAbierto] = useState(false)

  function cerrar() {
    setMapaAbierto(false)
    cerrarUbicacionMapaModal()
  }

  return (
    <div className="rounded-xl border border-[#D6E4F0] bg-[#F4F8FC] p-4 sm:p-5 text-left">
      <p className="text-[10px] font-bold uppercase tracking-wider text-[#1D4ED8]">Falta un dato para orientarte</p>
      <h3 className="mt-1.5 text-base sm:text-lg font-bold text-[#102A3A]">¿Dónde querés realizar la actividad?</h3>
      {texto && <p className="mt-1.5 text-xs sm:text-sm text-[#475569]">{texto}</p>}
      <div className="mt-4 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setMapaAbierto(true)}
          className="inline-flex items-center rounded-md bg-[#2F4894] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#243875] cursor-pointer"
        >
          Ver mapa
        </button>
        <button
          type="button"
          onClick={onEscribir}
          className="inline-flex items-center rounded-md px-3.5 py-2 text-xs font-semibold text-[#2F4894] hover:bg-white cursor-pointer"
        >
          Escribir la dirección
        </button>
      </div>

      {mapaAbierto && (
        <div className="fixed inset-0 z-[9999] flex items-center justify-center bg-slate-900/40 p-4" role="dialog" aria-modal="true" aria-label="Elegir ubicación en el mapa">
          <div className="flex w-full max-w-3xl flex-col gap-3 rounded-2xl bg-white p-4 shadow-xl sm:p-6">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h4 className="text-lg font-bold text-[#143146]">Marcá el local en el mapa</h4>
                <p className="text-xs text-[#647887]">Tocá el lugar exacto. Vamos a buscar la dirección más cercana para que la confirmes.</p>
              </div>
              <button type="button" onClick={cerrar} aria-label="Cerrar" className="h-9 w-9 shrink-0 rounded-lg bg-[#EFF4F9] text-[#143146] hover:bg-[#E1EBF4] cursor-pointer">
                ✕
              </button>
            </div>
            <div className="h-[55vh] min-h-[280px] w-full overflow-hidden rounded-xl">
              <MapLoader lat={punto.lat} lng={punto.lng} height="100%" onLocationClick={(lat, lng) => seleccionarUbicacionEnMapa(lat, lng)} />
            </div>
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-sm text-[#143146]">
                {ubicacionMapaModal?.cargandoDireccion
                  ? "Buscando la dirección…"
                  : ubicacionMapaModal?.direccion
                    ? <>Dirección: <strong>{ubicacionMapaModal.direccion}</strong></>
                    : "Todavía no marcaste un lugar."}
              </p>
              <button
                type="button"
                disabled={!ubicacionMapaModal?.direccion || ubicacionMapaModal.cargandoDireccion || cargando}
                onClick={() => {
                  setMapaAbierto(false)
                  void usarUbicacionDelMapa()
                }}
                className="rounded-xl bg-[#143146] px-5 py-2.5 text-sm font-semibold text-white hover:bg-[#1D3E58] disabled:opacity-50 cursor-pointer"
              >
                Usar esta dirección
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

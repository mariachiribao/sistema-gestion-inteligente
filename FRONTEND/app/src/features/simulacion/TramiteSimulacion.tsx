"use client"

import { useSimulacion } from "./use-simulacion"
import { SelectorTipoTramite } from "./components/SelectorTipoTramite"
import { FormularioDatosSolicitante } from "./components/FormularioDatosSolicitante"
import { UbicacionSimulacion } from "./components/UbicacionSimulacion"
import { ActividadSimulacion } from "./components/ActividadSimulacion"
import { PasoResumenSimulacion } from "./components/ResumenSimulacion"
import { NavSimulacion } from "./components/NavSimulacion"
import { SubirDocumentosSimulacion } from "./components/SubirDocumentosSimulacion"

function ContenidoSimulacion() {
    const {
        pasoActual,
        documentos,
        setDocumentos,
        irPasoAnterior,
        irPasoSiguiente,
    } = useSimulacion()

    return (
        <div className="mx-auto w-full max-w-5xl px-4 pt-6 sm:px-6 sm:pt-8">
            <NavSimulacion permitirSaltoLibre />

            {pasoActual === "tramite" && <SelectorTipoTramite />}

            {pasoActual === "solicitante" && <FormularioDatosSolicitante />}

            {pasoActual === "ubicacion" && <UbicacionSimulacion />}

            {pasoActual === "actividad" && <ActividadSimulacion />}

            {pasoActual === "documento" && (
                <SubirDocumentosSimulacion
                    documentos={documentos}
                    onChangeDocumentos={setDocumentos}
                    onAtras={irPasoAnterior}
                    onContinuarAlResumen={irPasoSiguiente}
                />
            )}

            {pasoActual === "resumen" && <PasoResumenSimulacion />}
        </div>
    )
}

export function TramiteSimulado() {
    return (
        <section className="w-full max-w-full overflow-x-hidden pb-4 text-slate-900">
            <ContenidoSimulacion />
        </section>
    )
}
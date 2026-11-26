'use client';

import { Boton } from "../../components/Boton";
import { useConsulta } from "../../features/consulta/use-consulta";
import { Main } from "../../features/main/Main";
import QueryStartedLayout from "../../features/queryStarted/QueryStartedLayout";
import { SimulacionProvider } from "../../features/simulacion/simulacion-provider";
import { TramiteSimulado } from "../../features/simulacion/TramiteSimulacion";
import { useSimulacion } from "../../features/simulacion/use-simulacion";
import { QuerySelector } from "./QuerySelector";

function ContenidoLayout() {
    const { consultaIniciada } = useConsulta();
    const { simulacionActiva, cerrarSimulacion } = useSimulacion();

    if (simulacionActiva) {
        return (
            <main className="w-full max-w-full px-4 pt-4 pb-8 sm:px-8">
                <div className="mx-auto w-full max-w-6xl">
                    <TramiteSimulado />
                    <div className="mt-4 flex justify-center">
                        <Boton
                            type="button"
                            variante="secundario"
                            onClick={cerrarSimulacion}
                            className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-[#B7CDE5] bg-white px-4 py-2 text-xs font-semibold text-[#1D3343] shadow-2xs transition-colors hover:bg-[#EDF2F8]"
                        >
                            ← Salir de la simulación
                        </Boton>
                    </div>
                </div>
            </main>
        );
    }

    return (
        <>
            <div className="w-full max-w-full">
                <QuerySelector />
            </div>

            {consultaIniciada ? (
                <main className="w-full max-w-full flex-1">
                    <QueryStartedLayout />
                </main>
            ) : (
                <main className="w-full max-w-full flex-1">
                    <Main />
                </main>
            )}
        </>
    );
}

export default function PageLayout() {
    return (
        <SimulacionProvider>
            <div className="flex min-h-dvh w-full max-w-full flex-col overflow-x-hidden bg-zinc-50 font-sans">
                <ContenidoLayout />
            </div>
        </SimulacionProvider>
    );
}
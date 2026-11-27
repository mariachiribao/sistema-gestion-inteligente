"use client"

import Nav from "../../../components/nav/Nav"
import { QueryAddress } from "../components/QueryAddress"
import { Banner } from "../components/Banner"
import { ResultadosHabilitacion } from "../components/ResultadoHabilitacion"
import { RecorridoTramite } from "../components/RecorridoTramite"
import { FuentesOficiales } from "../components/FuentesOficiales"
import { AsistenteTadia } from "../../chat/AsistenteTadia"
import { RequisitosCaso } from "../components/RequisitosCaso"
import { NavSeccionesConsulta } from "../components/NavSeccionesConsulta"
import { TarjetasConsultaProvider } from "../use-tarjetas-consulta"

export function QueryStarted() {
    return (
        <TarjetasConsultaProvider>
            <section className="relative flex min-h-dvh w-full max-w-full flex-col overflow-x-hidden bg-[#FAFAFA] pb-14 text-slate-900 sm:pb-20">

                <header className="flex w-[85%] items-center place-self-center bg-white">
                    <Nav />
                    <NavSeccionesConsulta />
                </header>

                <section className="flex w-full flex-col items-center gap-6 sm:gap-8">
                    <section className="w-full">
                        <Banner />
                    </section>

                    <section className="flex flex-col w-full items-center sm:flex-row gap-3 lg:w-[85%]">
                        <section className="flex w-full max-w-7xl flex-col gap-6 px-4 sm:gap-8 sm:px-6 lg:w-[85%] lg:px-0">
                            <section id="sec-resultados" className="w-full scroll-mt-24">
                                <ResultadosHabilitacion />
                            </section>

                            <section id="sec-recorrido" className="w-full min-w-0 scroll-mt-24">
                                <RecorridoTramite />
                            </section>

                            <section id="sec-requisitos" className="w-full min-w-0 scroll-mt-24">
                                <RequisitosCaso />
                            </section>

                            <section id="sec-ubicacion" className="w-full min-w-0 scroll-mt-24">
                                <QueryAddress />
                            </section>

                            <section className="flex w-full min-w-0 flex-col justify-between gap-6 lg:w-[40%]">
                                <div id="sec-asistente" className="scroll-mt-24">
                                    <AsistenteTadia />
                                </div>
                            </section>
                        </section>
                        <section>
                            <div id="sec-fuentes" className="scroll-mt-24">
                                <FuentesOficiales />
                            </div>
                        </section>
                    </section>
                </section>
            </section>
        </TarjetasConsultaProvider>
    )
}
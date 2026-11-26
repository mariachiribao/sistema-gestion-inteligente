"use client"

import Nav from "../../../components/nav/Nav"
import { QueryAddress } from "../components/QueryAddress"
import { Banner } from "../components/Banner"
import { ResultadosHabilitacion } from "../components/ResultadoHabilitacion"
import { RecorridoTramite } from "../components/RecorridoTramite"
import { FuentesOficiales } from "../components/FuentesOficiales"
import { AsistenteTadia } from "../../chat/AsistenteTadia"
import { RequisitosCaso } from "../components/RequisitosCaso"

export function QueryStarted() {
    return (
        <section className="flex min-h-dvh w-full max-w-full flex-col overflow-x-hidden bg-[#FAFAFA] pb-14 text-slate-900 sm:pb-20">
            <header className="flex w-full justify-center bg-white">
                <Nav />
            </header>

            <section className="flex w-full flex-col items-center gap-6 sm:gap-8">
                <section className="w-full">
                    <Banner />
                </section>

                <section className="flex w-full max-w-7xl flex-col gap-6 px-4 sm:gap-8 sm:px-6 lg:w-[85%] lg:px-0">
                    <section className="w-full">
                        <ResultadosHabilitacion />
                    </section>

                    <section className="flex w-full flex-col gap-6 lg:flex-row lg:items-start lg:gap-4">
                        <section className="w-full min-w-0 lg:w-[60%]">
                            <RecorridoTramite />
                        </section>

                        <section className="flex w-full min-w-0 flex-col justify-between gap-6 lg:w-[40%]">
                            <AsistenteTadia />
                            <FuentesOficiales />
                        </section>
                    </section>

                    <section className="w-full min-w-0">
                        <RequisitosCaso />
                    </section>

                    <section className="w-full min-w-0">
                        <QueryAddress />
                    </section>
                </section>
            </section>
        </section>
    )
}
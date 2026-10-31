"use client"

import { FormularioConsulta2 } from "../components/ForumularioV2"
import { AnimatedBackground } from "../components/AnimatedBackground"
import { useConsulta } from "../../consulta/use-consulta"
import { PopUpConfirmarConsulta } from "../components/PopUpConfirm"

export function Banner() {
    const { pendiente, editar, confirmarConsulta } = useConsulta()

    return (
        <AnimatedBackground>
            <section className="flex items-center flex-col pt-16 pb-16 h-screen justify-between">

                <span className="inline-flex w-fit items-center rounded-full bg-white/10 px-3 py-1 text-[11px] font-medium tracking-wider text-white/70 backdrop-blur-sm">Lorem, ipsum dolor sit amet consectetur adipisicing elit.</span>

                <h1 className="text-8xl text-textColor md:text-6xl lg:text-7xl font-medium p-3 text-center">Todo empieza con<br />
                    lo que querés hacer.</h1>

                <span className="w-fitfont-medium tracking-wider backdrop-blur-sm p-3 text-[16px] text-textColor text-center">Contanos tu actividad y dónde pensás realizarla. Te orientaremos con información <br /> territorial y sobre trámites, respaldada por fuentes oficiales.</span>

                <FormularioConsulta2></FormularioConsulta2>

                <span className="text-textColor uppercase">BAC te guiará en el proceso.</span>

                {pendiente && (
                    <div className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-900/40 p-4">
                        <PopUpConfirmarConsulta
                            actividad={pendiente.context.activity.name ?? ""}
                            ubicacion={pendiente.context.activity.address ?? ""}
                            onEditar={editar}
                            onConfirmar={confirmarConsulta}
                        />
                    </div>
                )}
            </section>
        </AnimatedBackground>
    )
}
"use client"

import { MapLoader as MapLoader } from "../../mapa/components/MapLoader"
import { useConsulta } from "../use-consulta"


export function Mapa() {
    const { punto } = useConsulta()
    return (
        <section className="flex flex-col min-w-0 flex-1 gap-4">
            <div className="w-full overflow-hidden rounded border border-zinc-200 dark:border-zinc-800">
                <MapLoader lat={punto.lat} lng={punto.lng} height="50rem" withPlaces radius={0.4} />
            </div>
        </section>
    )
}
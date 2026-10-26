"use client"

import { useConsulta } from "../../features/consulta/use-consulta"
import { MapLoader } from "../../features/mapa/components/MapLoader"
import ResumeCase from "../resumeCase/ResumeCase"
import UbicResume from "../resumeCase/UbicResume"

export function MainStarted() {
  const { punto, consultaConfirmada } = useConsulta()

  return (
    <section className=" flex w-full flex-col gap-10">
      <section className="w-full">
        <MapLoader lat={punto.lat} lng={punto.lng} height={"20rem"} withPlaces={true} radius={0.1} ></MapLoader>
      </section>
      <section className="flex flex-row flex-1 items-center justify-center">
        <div className="w-[20%]">

        </div>
        <div className="flex w-[60%] flex-col gap-10">
          <ResumeCase />
          {consultaConfirmada && <UbicResume data={consultaConfirmada.context.territory} />}
        </div>
        <div className="w-[20%]">

        </div>
      </section>
    </section>
  )
}
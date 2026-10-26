import type { DatosConsulta } from "../../features/consulta/types"
import { ConsultaCard } from "./components/ConsultaCard"

type UbicResumeProps = {
  data: DatosConsulta
}

export default function UbicResume({ data }: UbicResumeProps) {
  return (
    <section className="w-full" aria-label="Resumen de ubicación">
      <ConsultaCard data={data} />
    </section>
  )
}
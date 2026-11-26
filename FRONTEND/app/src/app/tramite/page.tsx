import { TramiteSimulado } from "../../features/tramite/TramiteSimulado"

export const metadata = {
  title: "Simulación del trámite · TADiA",
  description: "Ensayo del trámite exprés (TAD N° 2228). Simulación sin validez oficial.",
}

export default function TramitePage() {
  return <TramiteSimulado />
}

import type { DatosSolicitanteValues } from "./simulacion-types"

const PERFILES_FICTICIOS: Array<Partial<DatosSolicitanteValues>> = [
  {
    apellido: "Gómez",
    nombre: "Lucía Valentina",
    tipoDocumento: "DNI",
    numeroDocumento: "34567891",
    cuit: "20-10000001-7",
    tipoIngresosBrutos: "Régimen Simplificado",
    numeroIngresosBrutos: "34567891-3",
    torre: "",
    piso: "1",
    deptoUf: "B",
    codigoPostal: "C1040",
    provincia: "Ciudad Autónoma de Buenos Aires",
    localidad: "Buenos Aires",
    telefonoMovil: "+54 9 11 5842-1930",
    telefono: "11 4951-2280",
    email: "lucia.gomez@ejemplo.com.ar",
    rolFirmante: "misma_persona",
  },
  {
    apellido: "Fernández",
    nombre: "Martín Ezequiel",
    tipoDocumento: "DNI",
    numeroDocumento: "31892450",
    cuit: "30-10000003-9",
    tipoIngresosBrutos: "Convenio Multilateral",
    numeroIngresosBrutos: "901-318924-5",
    torre: "A",
    piso: "PB",
    deptoUf: "1",
    codigoPostal: "C1055",
    provincia: "Ciudad Autónoma de Buenos Aires",
    localidad: "Buenos Aires",
    telefonoMovil: "+54 9 11 6214-7705",
    telefono: "11 4372-8910",
    email: "mfernandez.gestion@ejemplo.com.ar",
    rolFirmante: "apoderado",
  },
]

export function generarDatosFicticiosSolicitante(
  actual: DatosSolicitanteValues,
  indice = 0
): DatosSolicitanteValues {
  const base = PERFILES_FICTICIOS[indice % PERFILES_FICTICIOS.length]

  return {
    ...actual,
    ...base,
    // Conserva calle y altura si ya se extrajeron de la consulta; si no, usa un valor de ejemplo
    calle: actual.calle.trim() || "Corrientes",
    nroPuerta: actual.nroPuerta.trim() || "2500",
  }
}
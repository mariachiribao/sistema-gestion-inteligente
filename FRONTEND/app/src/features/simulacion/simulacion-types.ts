export type PasoSimulacion =
  | "tramite"
  | "solicitante"
  | "ubicacion"
  | "actividad"
  | "documento"
  | "resumen"

export type TipoTramiteSimulacion = "habilitacion_expres" | "licencia"

export type TipoDocumento = "DNI" | "LC" | "LE" | "CI" | "Pasaporte"

export type TipoIngresosBrutos =
  | "Régimen Simplificado"
  | "Convenio Multilateral"
  | "Régimen General"
  | "Exento"

export type RolFirmante = "misma_persona" | "apoderado"

export interface DatosSolicitanteValues {
  apellido: string
  nombre: string
  tipoDocumento: TipoDocumento
  numeroDocumento: string
  cuit: string
  tipoIngresosBrutos: TipoIngresosBrutos
  numeroIngresosBrutos: string
  calle: string
  nroPuerta: string
  torre: string
  piso: string
  deptoUf: string
  codigoPostal: string
  provincia: string
  localidad: string
  telefonoMovil: string
  telefono: string
  email: string
  rolFirmante: RolFirmante
}
export type ConsultaRespuesta = {
  query_id: string
  answer: string
  context: {
    activity: {
      name?: string      
      address?: string
    }
    location: {
      latitude: number
      longitude: number
      smp: string | null
    }
    territory: Record<string, unknown>
    procedures: unknown[]
  }
  evidence: unknown[]
}
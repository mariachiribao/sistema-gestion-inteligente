import consulta from "../../mapa/fixtures/consulta.json"

export async function consultar(texto: string) {
  await new Promise((resolve) => setTimeout(resolve, 300))
  return { ...consulta, query: texto }
}
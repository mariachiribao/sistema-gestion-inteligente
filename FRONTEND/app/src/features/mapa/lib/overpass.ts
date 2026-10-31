import { PlaceFeature } from "../types"

const OVERPASS_URL =
  "https://overpass.nextgis.com/my-6rtzvkk9Qd47V2nHykTAF9Arg8eM5bNT/api/interpreter"

export async function queryOverpass(query: string): Promise<any> {
  const response = await fetch(OVERPASS_URL, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: `data=${encodeURIComponent(query)}`,
  })

  const text = await response.text()

  if (!response.ok || text.trim().startsWith("<?xml") || text.trim().startsWith("<")) {
    if (text.includes("duplicate_query")) throw new Error("duplicate_query")
    console.error("[Overpass] Error completo:", text)
    throw new Error(`Overpass error (${response.status})`)
  }

  return JSON.parse(text)
}

export function buildGastronomicQuery(
  lat: number,
  lon: number,
  radiusMeters: number,
  refreshKey: number
) {
  const uniqueComment = `// ${Date.now()}-${refreshKey}`
  return `
    [out:json][timeout:25];
    (
      node["amenity"~"^(restaurant|cafe|bar|pub|fast_food|food_court|ice_cream|biergarten)$"](around:${radiusMeters},${lat},${lon});
      way["amenity"~"^(restaurant|cafe|bar|pub|fast_food|food_court|ice_cream|biergarten)$"](around:${radiusMeters},${lat},${lon});
    );
    out center;
    ${uniqueComment}
  `.trim()
}

export function mapOverpassElements(elements: any[]): PlaceFeature[] {
  return elements
    .filter((el) => el.lat && el.lon)
    .map((el) => {
      const tags = el.tags || {}
      const address = [
        tags["addr:street"],
        tags["addr:housenumber"],
        tags["addr:city"],
      ]
        .filter(Boolean)
        .join(", ")

      return {
        type: "Feature" as const,
        geometry: {
          type: "Point" as const,
          coordinates: [el.lon, el.lat],
        },
        properties: {
          name: tags.name || "Sin nombre",
          amenity: tags.amenity || "",
          cuisine: tags.cuisine || "",
          opening_hours: tags.opening_hours || "",
          phone: tags.phone || tags["contact:phone"] || "",
          website: tags.website || tags["contact:website"] || "",
          address,
          outdoor_seating: tags.outdoor_seating || "",
          takeaway: tags.takeaway || "",
          delivery: tags.delivery || "",
        },
      }
    })
}
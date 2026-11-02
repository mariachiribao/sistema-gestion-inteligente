import { useEffect, useRef, useState } from "react"
import { buildGastronomicQuery, mapOverpassElements } from "../lib/overpass"
import { getCacheKey, getFromCache, saveToCache } from "../Utils/session-cache"
import { FeatureCollection } from "../types"
import { queryOverpassAction } from "../actionsMap"

export function useGastronomicPlaces(
  lat: number | null,
  lon: number | null,
  radiusKm: number = 1,
  refreshKey: number = 0
) {
  const [data, setData] = useState<FeatureCollection | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const lastQueryRef = useRef<string | null>(null)

  useEffect(() => {
    if (lat == null || lon == null) {
      setData(null)
      setLoading(false)
      return
    }

    // Limpiar puntos anteriores al cambiar radio
    setData(null)
    setError(null)
    setLoading(true)

    const cacheKey = getCacheKey(lat, lon, radiusKm)

    if (refreshKey === 0) {
      const cached = getFromCache<FeatureCollection>(cacheKey)
      if (cached) {
        setData(cached)
        setLoading(false)
        setError(null)
        return
      }
    }

    const query = buildGastronomicQuery(
      lat,
      lon,
      Math.round(radiusKm * 1000),
      refreshKey
    )

    if (lastQueryRef.current === query) return

    let cancelled = false
    lastQueryRef.current = query

    ;(async () => {
      try {
        const json = await queryOverpassAction(query)
        if (cancelled) return

        const result: FeatureCollection = {
          type: "FeatureCollection",
          features: mapOverpassElements(json.elements || []),
        }

        setData(result)
        if (refreshKey === 0) saveToCache(cacheKey, result)
      } catch (err: any) {
        if (cancelled) return

        setError(
          err.message === "duplicate_query"
            ? "Consulta reciente, espera un momento o refresca más tarde"
            : err.message || "Error al cargar locales"
        )
        setData(null)
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()

    return () => {
      cancelled = true
      lastQueryRef.current = null
    }
  }, [lat, lon, radiusKm, refreshKey])

  return { data, loading, error }
}
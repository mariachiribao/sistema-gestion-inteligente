"use client"

import { useEffect, useRef, useState, type ComponentType } from "react"
import type { MapProps } from "../types.js"
import { useGastronomicPlaces } from "../hooks/UseGastronomicPlaces"
import * as maplibregl from "maplibre-gl"
import type { GeoJSONSource, Map as MapLibreMap, Popup } from "maplibre-gl"
import type { Feature, Polygon } from "geojson"

// Íconos según el tipo de local
const amenityIcons: Record<string, string> = {
  cafe: "☕",
  restaurant: "🍽️",
  bar: "🍺",
  pub: "🍻",
  fast_food: "🍔",
  ice_cream: "🍦",
  biergarten: "🍻",
  food_court: "🥡",
}

function getAmenityIcon(amenity?: string) {
  return amenityIcons[amenity || ""] || "📍"
}

export function MapLoader({
  lat,
  lng,
  height,
  withPlaces = false,
  radius = 1,
}: MapProps) {
  const [Mapa, setMapa] = useState<
    ComponentType<MapProps & { onMapLoad?: (map: MapLibreMap) => void }> | null
  >(null)
  const mapRef = useRef<MapLibreMap | null>(null)
  const popupRef = useRef<Popup | null>(null)

  const places = useGastronomicPlaces(lat, lng, radius)
  const { data, loading, error } = withPlaces ? places : { data: null, loading: false, error: null }

  useEffect(() => {
    import("./Map").then((m) => setMapa(() => m.AddressMap))
  }, [])

  useEffect(() => {
    const map = mapRef.current
    if (!withPlaces || !map || !data) return

    const addOrUpdateLayers = () => {
      const radiusMeters = radius * 1000

      // Generar un polígono circular aproximado
      function createCirclePolygon(center: [number, number], radiusM: number, points = 64): Feature<Polygon> {
        const coords: [number, number][] = []
        const distanceX = radiusM / (111320 * Math.cos((center[1] * Math.PI) / 180))
        const distanceY = radiusM / 110540

        for (let i = 0; i < points; i++) {
          const theta = (i / points) * (2 * Math.PI)
          const x = distanceX * Math.cos(theta)
          const y = distanceY * Math.sin(theta)
          coords.push([center[0] + x, center[1] + y])
        }
        coords.push(coords[0]) // cerrar el polígono

        return {
          type: "Feature",
          geometry: {
            type: "Polygon",
            coordinates: [coords],
          },
          properties: {},
        }
      }

      const circleFeature = createCirclePolygon([lng, lat], radiusMeters)

      // Source del área de búsqueda
      if (map.getSource("search-radius")) {
        (map.getSource("search-radius") as GeoJSONSource).setData(circleFeature)
      } else {
        map.addSource("search-radius", {
          type: "geojson",
          data: circleFeature,
        })

        // Relleno semitransparente
        map.addLayer({
          id: "search-radius-fill",
          type: "fill",
          source: "search-radius",
          paint: {
            "fill-color": "#3498db",
            "fill-opacity": 0.12,
          },
        })

        // Borde del círculo
        map.addLayer({
          id: "search-radius-line",
          type: "line",
          source: "search-radius",
          paint: {
            "line-color": "#3498db",
            "line-width": 2,
            "line-opacity": 0.6,
          },
        })
      }

      // Source
      if (map.getSource("gastronomic")) {
        (map.getSource("gastronomic") as GeoJSONSource).setData(data)
      } else {
        map.addSource("gastronomic", {
          type: "geojson",
          data,
        })
      }

      if (!map.getLayer("gastronomic-labels")) {
        map.addLayer({
          id: "gastronomic-labels",
          type: "symbol",
          source: "gastronomic",
          layout: {
            "text-field": [
              "format",
              [
                "match",
                ["get", "amenity"],
                "cafe", "☕",
                "restaurant", "🍽️",
                "bar", "🍺",
                "pub", "🍻",
                "fast_food", "🍔",
                "ice_cream", "🍦",
                "biergarten", "🍻",
                "food_court", "🥡",
                "📍"
              ],
              { "font-scale": 1.4 },
              "\n",
              ["get", "name"],
              { "font-scale": 0.9 }
            ],
            "text-font": ["Open Sans Bold", "Arial Unicode MS Bold"],
            "text-size": 13,
            "text-offset": [0, 0],
            "text-anchor": "center",
            "text-allow-overlap": false,
          },
          paint: {
            "text-color": "#2c3e50",
            "text-halo-color": "#ffffff",
            "text-halo-width": 2,
          },
        })
      }

      // Click en los puntos → mostrar popup con el resto de la info
      map.on("click", "gastronomic-labels", (e) => {
        if (!e.features?.length) return

        const feature = e.features[0]
        const props = feature.properties as any
        const coordinates = (feature.geometry as any).coordinates.slice() as [number, number]

        // Evitar que el popup se mueva con el zoom
        while (Math.abs(e.lngLat.lng - coordinates[0]) > 180) {
          coordinates[0] += e.lngLat.lng > coordinates[0] ? 360 : -360
        }

        const icon = getAmenityIcon(props.amenity)

        // Contenido del popup
        const html = `
          <div style="font-family: system-ui, sans-serif; font-size: 13px; line-height: 1.4; max-width: 260px;">
            <strong style="font-size: 15px;">${icon} ${props.name || "Sin nombre"}</strong><br/>
            ${props.amenity ? `<div><b>Tipo:</b> ${props.amenity}</div>` : ""}
            ${props.cuisine ? `<div><b>Cocina:</b> ${props.cuisine}</div>` : ""}
            ${props.opening_hours ? `<div><b>Horarios:</b> ${props.opening_hours}</div>` : ""}
            ${props.address ? `<div><b>Dirección:</b> ${props.address}</div>` : ""}
            ${props.phone ? `<div><b>Teléfono:</b> ${props.phone}</div>` : ""}
            ${props.website ? `<div><b>Web:</b> <a href="${props.website}" target="_blank" rel="noopener">${props.website}</a></div>` : ""}
            ${props.outdoor_seating ? `<div><b>Terraza:</b> ${props.outdoor_seating}</div>` : ""}
            ${props.takeaway ? `<div><b>Takeaway:</b> ${props.takeaway}</div>` : ""}
            ${props.delivery ? `<div><b>Delivery:</b> ${props.delivery}</div>` : ""}
          </div>
        `

        // Cerrar popup anterior si existe
        if (popupRef.current) {
          popupRef.current.remove()
        }

        popupRef.current = new maplibregl.Popup({ closeButton: true, maxWidth: "280px" })
          .setLngLat(coordinates)
          .setHTML(html)
          .addTo(map)
      })

      // Cambiar cursor al pasar por encima
      map.on("mouseenter", "gastronomic-labels", () => {
        map.getCanvas().style.cursor = "pointer"
      })
      map.on("mouseleave", "gastronomic-labels", () => {
        map.getCanvas().style.cursor = ""
      })
    }

    if (map.isStyleLoaded()) {
      addOrUpdateLayers()
    } else {
      map.once("load", addOrUpdateLayers)
    }
  }, [data, withPlaces])

  if (!Mapa) {
    return <div style={{ width: "100%", height }} />
  }

  return (
    <>
      <Mapa
        lat={lat}
        lng={lng}
        height={height}
        onMapLoad={(map) => {
          mapRef.current = map

         /*  map.on("load", () => {
            const style = map.getStyle()
            if (!style?.layers) return

            style.layers.forEach((layer) => {
              const id = layer.id.toLowerCase()

              // Oculta capas que suelen ser íconos de locales/POIs
              if (
                id.includes("poi") ||
                id.includes("amenity") ||
                id.includes("shop") ||
                id.includes("label") && id.includes("poi")
              ) {
                if (map.getLayer(layer.id)) {
                  map.setLayoutProperty(layer.id, "visibility", "none")
                }
              }
            })
          })

          map.on("load", () => {
            const style = map.getStyle()
            if (!style?.layers) return

            const transportLayers: string[] = []

            style.layers.forEach((layer) => {
              const id = layer.id.toLowerCase()

              const isTransport =
                id.includes("transit") ||
                id.includes("transport") ||
                id.includes("railway") ||
                id.includes("subway") ||
                id.includes("bus") ||
                id.includes("station") ||
                id.includes("stop") ||
                id.includes("tram") ||
                id.includes("ferry")

              const isPoi =
                id.includes("poi") ||
                id.includes("amenity") ||
                id.includes("shop") ||
                (id.includes("label") && id.includes("poi"))

              if (isPoi && !isTransport) {
                if (map.getLayer(layer.id)) {
                  map.setLayoutProperty(layer.id, "visibility", "none")
                }
              }

              // Guardamos las capas de transporte para poder hacerles click
              if (isTransport && map.getLayer(layer.id)) {
                transportLayers.push(layer.id)
              }
            })

            // Click en capas de transporte
            transportLayers.forEach((layerId) => {
              map.on("click", layerId, (e) => {
                if (!e.features?.length) return

                const feature = e.features[0]
                const props = feature.properties || {}

                // Armamos el HTML con las propiedades que tenga el feature
                const entries = Object.entries(props)
                  .filter(([_, value]) => value != null && value !== "")
                  .map(([key, value]) => `<div><b>${key}:</b> ${value}</div>`)
                  .join("")

                const html = `
        <div style="font-family: system-ui, sans-serif; font-size: 13px; line-height: 1.4; max-width: 260px;">
          <strong style="font-size: 14px;">${props.name || props.ref || "Transporte"}</strong>
          ${entries ? `<div style="margin-top: 6px;">${entries}</div>` : ""}
        </div>
      `

                if (popupRef.current) popupRef.current.remove()

                popupRef.current = new maplibregl.Popup({ closeButton: true, maxWidth: "280px" })
                  .setLngLat(e.lngLat)
                  .setHTML(html)
                  .addTo(map)
              })

              // Cursor pointer
              map.on("mouseenter", layerId, () => {
                map.getCanvas().style.cursor = "pointer"
              })
              map.on("mouseleave", layerId, () => {
                map.getCanvas().style.cursor = ""
              })
            })
          }) */
        }}
      />
      {withPlaces && loading && <div>Cargando locales...</div>}
      {withPlaces && error && <div>Error: {error}</div>}
      {withPlaces && data && <div>{data.features.length} locales encontrados</div>}
    </>
  )
}
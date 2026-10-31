"use client"

import { useEffect, useRef } from "react"
import { AttributionControl, FullscreenControl, GeolocateControl, Map, Marker, NavigationControl, ScaleControl, setWorkerUrl } from "maplibre-gl"
import "maplibre-gl/dist/maplibre-gl.css"
import type { MapProps } from "../types.js"

setWorkerUrl("/maplibre/maplibre-gl-worker.mjs")

export function AddressMap({ lat, lng, height, onMapLoad }: MapProps) {
  const container = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!container.current) return

    const map = new Map({
      container: container.current,
      style: 'https://tiles.openfreemap.org/styles/liberty',
      center: [lng, lat],
      zoom: 15,
    })

    map.on("load", () => {
      const style = map.getStyle()
      if (!style?.layers) return      
    })

    map.addControl(new NavigationControl(), "top-right")
    map.addControl(new FullscreenControl(), "top-right")
    map.addControl(new ScaleControl({ unit: "metric" }), "bottom-left")
    map.addControl(
      {
        onAdd() {
          const button = document.createElement("button")
          button.type = "button"
          button.textContent = "⌖"
          button.title = "Volver al punto"
          button.className = "maplibregl-ctrl-icon"
          button.style.width = "29px"
          button.style.height = "29px"
          button.onclick = () => {
            map.flyTo({ center: [lng, lat], zoom: 15 })
          }

          const group = document.createElement("div")
          group.className = "maplibregl-ctrl maplibregl-ctrl-group"
          group.appendChild(button)
          return group
        },
        onRemove() { },
      },
      "top-right"
    )

    new Marker().setLngLat([lng, lat]).addTo(map)

    onMapLoad?.(map)

    return () => map.remove()
  }, [lat, lng])

  return <div ref={container} style={{ width: "100%", height: height }} />
}
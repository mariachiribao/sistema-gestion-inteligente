"use client"

import { useEffect, useRef, useState, type ComponentType } from "react"
import type { MapProps, MapLoaderProps } from "../types.js"
import { useGastronomicPlaces } from "../hooks/UseGastronomicPlaces"
import type { Map as MapLibreMap } from "maplibre-gl"
import { useConsulta } from "../../consulta/use-consulta"
import { useGastronomicLayers } from "../hooks/UseGastronomicLayers"
import { useAnalysisLayers } from "../hooks/UseAnalysisLayers"
import { MapStatusBadge } from "./MapStatusBadge"
import { MapRadiusControl } from "./MapRadiusControl"
import { MapCoverLoader } from "./MapLoaderCover"

export function MapLoader({
  lat,
  lng,
  height,
  withPlaces = false,
  radius = 1,
  onRadiusChange,
  onRadiusCommit,
  onLocationClick,
  analysisLayers,
  territoryData,
  bloqueado = false,
}: MapLoaderProps) {
  const { radius: committedRadius } = useConsulta()
  const [Mapa, setMapa] = useState<ComponentType<
    MapProps & { onMapLoad?: (map: MapLibreMap) => void }
  > | null>(null)
  const [mapReady, setMapReady] = useState(false)
  const mapRef = useRef<MapLibreMap | null>(null)

  const placesLayerEnabled = analysisLayers
    ? withPlaces && analysisLayers.usosSuelo
    : withPlaces

  const places = useGastronomicPlaces(lat, lng, committedRadius)
  const { data, loading, error } = placesLayerEnabled
    ? places
    : { data: null, loading: false, error: null }

  useEffect(() => {
    let active = true
    import("./Map")
      .then((m) => {
        if (active) setMapa(() => m.AddressMap)
      })
      .catch((err) => {
        console.error("Error cargando ./Map:", err)
      })
    return () => {
      active = false
    }
  }, [])

  useAnalysisLayers(
    mapRef.current,
    lat,
    lng,
    analysisLayers,
    territoryData,
    Boolean(analysisLayers) && mapReady
  )

  useGastronomicLayers(
    mapRef.current,
    data,
    lat,
    lng,
    radius,
    placesLayerEnabled && mapReady
  )

  const isTailwindHeightClass =
    typeof height === "string" &&
    (/^h-/.test(height.trim()) || /\bh-/.test(height))

  const wrapperClassName = `relative w-full ${
    isTailwindHeightClass ? height : ""
  }`.trim()

  const wrapperStyle = isTailwindHeightClass ? undefined : { height }

  if (!Mapa) {
    return <div className={wrapperClassName} style={wrapperStyle} />
  }

  return (
    <div className={wrapperClassName} style={wrapperStyle}>
      <Mapa
        lat={lat}
        lng={lng}
        height={isTailwindHeightClass ? "100%" : height}
        offsetCenterRight={Boolean(analysisLayers)}
        onLocationClick={bloqueado ? undefined : onLocationClick}
        bloqueado={bloqueado}
        onMapLoad={(map) => {
          mapRef.current = map
          setMapReady(true)
        }}
      />

      {placesLayerEnabled && (
        <>
          <MapCoverLoader loading={loading} />
          <MapStatusBadge
            loading={loading}
            error={error}
            count={data?.features.length}
          />

          {onRadiusChange && onRadiusCommit && !bloqueado && (
            <MapRadiusControl
              radius={radius}
              onChange={onRadiusChange}
              onCommit={onRadiusCommit}
            />
          )}
        </>
      )}
    </div>
  )
}
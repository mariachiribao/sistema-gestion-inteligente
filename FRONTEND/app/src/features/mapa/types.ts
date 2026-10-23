import { Map } from "maplibre-gl"

export type MapProps = {
  lat: number
  lng: number
  height: string
  onMapLoad?: (map: Map) => void
  withPlaces?: boolean
  radius?: number
}

export type Coordenadas = {
  lat: number
  lng: number
}
// hooks/useGastronomicPlaces.ts
import { useState, useEffect } from 'react';

type PlaceFeature = {
  type: 'Feature';
  geometry: {
    type: 'Point';
    coordinates: [number, number];
  };
  properties: {
    name: string;
    amenity: string;
    cuisine: string;
    opening_hours: string;
    phone: string;
    website: string;
    address: string;
    outdoor_seating: string;
    takeaway: string;
    delivery: string;
  };
};

type FeatureCollection = {
  type: 'FeatureCollection';
  features: PlaceFeature[];
};

const OVERPASS_URLS = [
  'https://overpass.nextgis.com/my-6rtzvkk9Qd47V2nHykTAF9Arg8eM5bNT/api/interpreter',
  /*'https://overpass.kumi.systems/api/interpreter',
  'https://overpass.private.coffee/api/interpreter',
  'https://maps.mail.ru/osm/tools/overpass/api/interpreter',
  'https://overpass-api.de/api/interpreter',*/
];

async function queryOverpass(query: string): Promise<any> {
  let lastError: Error | null = null;

  for (const url of OVERPASS_URLS) {
    try {
      const response = await fetch(url, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/x-www-form-urlencoded',
        },
        body: `data=${encodeURIComponent(query)}`,
      });

      if (response.ok) {
        return await response.json();
      }

      lastError = new Error(`HTTP ${response.status}`);
    } catch (err: any) {
      lastError = err;
      // sigue con la siguiente instancia
    }
  }

  throw lastError || new Error('Todas las instancias de Overpass fallaron');
}

export function useGastronomicPlaces(
  lat: number | null,
  lon: number | null,
  radiusKm: number = 1
) {
  const [data, setData] = useState<FeatureCollection | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (lat == null || lon == null) return;

    let cancelled = false;

    const fetchPlaces = async () => {
      setLoading(true);
      setError(null);

      try {
        const radiusMeters = radiusKm * 1000;

        const query = `
          [out:json][timeout:25];
          (
            node["amenity"~"^(restaurant|cafe|bar|pub|fast_food|food_court|ice_cream|biergarten)$"](around:${radiusMeters},${lat},${lon});
            way["amenity"~"^(restaurant|cafe|bar|pub|fast_food|food_court|ice_cream|biergarten)$"](around:${radiusMeters},${lat},${lon});
          );
          out center;
        `;

        const json = await queryOverpass(query);

        const features: PlaceFeature[] = (json.elements || [])
          .filter((el: any) => el.lat && el.lon)
          .map((el: any) => {
            const tags = el.tags || {};

            const street = tags['addr:street'] || '';
            const number = tags['addr:housenumber'] || '';
            const city = tags['addr:city'] || '';
            const address = [street, number, city].filter(Boolean).join(', ') || '';

            return {
              type: 'Feature',
              geometry: {
                type: 'Point',
                coordinates: [el.lon, el.lat],
              },
              properties: {
                name: tags.name || 'Sin nombre',
                amenity: tags.amenity || '',
                cuisine: tags.cuisine || '',
                opening_hours: tags.opening_hours || '',
                phone: tags.phone || tags['contact:phone'] || '',
                website: tags.website || tags['contact:website'] || '',
                address,
                outdoor_seating: tags.outdoor_seating || '',
                takeaway: tags.takeaway || '',
                delivery: tags.delivery || '',
              },
            };
          });

        if (!cancelled) {
          setData({
            type: 'FeatureCollection',
            features,
          });
        }
      } catch (err: any) {
        if (!cancelled) {
          setError(err.message || 'Error desconocido');
          setData(null);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };

    fetchPlaces();

    return () => {
      cancelled = true;
    };
  }, [lat, lon, radiusKm]);

  return { data, loading, error };
}
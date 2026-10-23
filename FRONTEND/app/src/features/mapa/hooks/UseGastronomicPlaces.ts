// hooks/useGastronomicPlaces.ts
import { useState, useEffect, useRef } from 'react';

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

const OVERPASS_URL =
  'https://overpass.nextgis.com/my-6rtzvkk9Qd47V2nHykTAF9Arg8eM5bNT/api/interpreter';

const CACHE_PREFIX = 'gastro-places-';
const CACHE_DURATION_MS = 10 * 60 * 1000; // 10 minutos

function getCacheKey(lat: number, lon: number, radiusKm: number) {
  // Redondeamos para que pequeñas variaciones usen la misma clave
  const latKey = lat.toFixed(4);
  const lonKey = lon.toFixed(4);
  return `${CACHE_PREFIX}${latKey}_${lonKey}_${radiusKm}`;
}

function getFromCache(key: string): FeatureCollection | null {
  try {
    const raw = sessionStorage.getItem(key);
    if (!raw) return null;

    const { data, timestamp } = JSON.parse(raw);
    if (Date.now() - timestamp > CACHE_DURATION_MS) {
      sessionStorage.removeItem(key);
      return null;
    }
    return data;
  } catch {
    return null;
  }
}

function saveToCache(key: string, data: FeatureCollection) {
  try {
    sessionStorage.setItem(
      key,
      JSON.stringify({ data, timestamp: Date.now() })
    );
  } catch {
    // sessionStorage lleno o deshabilitado
  }
}

async function queryOverpass(query: string): Promise<any> {
  const response = await fetch(OVERPASS_URL, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/x-www-form-urlencoded',
    },
    body: `data=${encodeURIComponent(query)}`,
  });

  const text = await response.text();

  if (!response.ok || text.trim().startsWith('<?xml') || text.trim().startsWith('<')) {
    console.error('[Overpass] Error completo:');
    console.error(text);

    if (text.includes('duplicate_query')) {
      throw new Error('duplicate_query');
    }

    throw new Error(`Overpass error (${response.status})`);
  }

  return JSON.parse(text);
}

export function useGastronomicPlaces(
  lat: number | null,
  lon: number | null,
  radiusKm: number = 1
) {
  const [data, setData] = useState<FeatureCollection | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const lastQueryRef = useRef<string | null>(null);

  useEffect(() => {
    if (lat == null || lon == null) {
      setLoading(false);
      return;
    }

    const cacheKey = getCacheKey(lat, lon, radiusKm);

    // 1. Intentar cargar desde caché primero
    const cached = getFromCache(cacheKey);
    if (cached) {
      setData(cached);
      setLoading(false);
      setError(null);
      return;
    }

    const radiusMeters = Math.round(radiusKm * 1000);

    const uniqueComment = `// ${Date.now()}`;

    const query = `
      [out:json][timeout:25];
      (
        node["amenity"~"^(restaurant|cafe|bar|pub|fast_food|food_court|ice_cream|biergarten)$"](around:${radiusMeters},${lat},${lon});
        way["amenity"~"^(restaurant|cafe|bar|pub|fast_food|food_court|ice_cream|biergarten)$"](around:${radiusMeters},${lat},${lon});
      );
      out center;
      ${uniqueComment}
    `.trim();

    if (lastQueryRef.current === query) return;

    let cancelled = false;
    lastQueryRef.current = query;

    setLoading(true);
    setError(null);

    (async () => {
      try {
        const json = await queryOverpass(query);
        if (cancelled) return;

        const features: PlaceFeature[] = (json.elements || [])
          .filter((el: any) => el.lat && el.lon)
          .map((el: any) => {
            const tags = el.tags || {};

            const street = tags['addr:street'] || '';
            const number = tags['addr:housenumber'] || '';
            const city = tags['addr:city'] || '';
            const address = [street, number, city].filter(Boolean).join(', ') || '';

            return {
              type: 'Feature' as const,
              geometry: {
                type: 'Point' as const,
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

        const result: FeatureCollection = {
          type: 'FeatureCollection',
          features,
        };

        setData(result);
        saveToCache(cacheKey, result); // Guardar en caché
      } catch (err: any) {
        if (cancelled) return;

        console.error('[Overpass] Error:', err.message);

        if (err.message === 'duplicate_query') {
          setError('Consulta reciente, espera un momento o refresca más tarde');
        } else {
          setError(err.message || 'Error al cargar locales');
        }
        setData(null);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
      lastQueryRef.current = null;
    };
  }, [lat, lon, radiusKm]);

  return { data, loading, error };
}
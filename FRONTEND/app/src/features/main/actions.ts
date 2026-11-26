"use server";

import type { AssistantResponse, BackendErrorBody } from "./types";
import { backendHeaders } from "./backend";

export type TerritoryInput = {
  /** Texto libre: el backend interpreta actividad, dirección y m² */
  query?: string;
  activity?: string;
  address?: string;
  surface_m2?: number | null;
  /** Al confirmar un rubro ambiguo (ej. 1.5 vs 1.5.3) */
  activity_code?: string;
};

export async function preguntarAlAsistente(
  queryRunId: string,
  pregunta: string
): Promise<AssistantResponse> {
  const res = await fetch(`https://sistema-gestion-inteligente.onrender.com/api/v1/assistant`, {
    method: "POST",
    headers: await backendHeaders(),
    body: JSON.stringify({
      query_run_id: queryRunId,
      question: pregunta.trim(),
    }),
    cache: "no-store",
  });

  const data = await res.json();
  if (!res.ok) {
    throw data as BackendErrorBody;
  }
  return data as AssistantResponse;
}

/**
 * Consulta territorial. Sin cache en server: el query_run_id
 * debe vivir en el estado del cliente para no mezclar usuarios.
 */
export async function consultarTerritorioConDatos(input: TerritoryInput) {
  const backendUrl = process.env.BACKEND_URL;
  if (!backendUrl) throw new Error("BACKEND_URL no configurada");

  const payload: Record<string, any> = {
    activity: actividad,
    address: direccion,
    // Pide el polígono oficial de la parcela (territory.parcel.geometry, MultiPolygon EPSG:4326).
    // Sin esto el backend devuelve geometry: null y el mapa dibuja un rectángulo aproximado.
    include_geometry: true,
  };

  if (input.query?.trim()) {
    payload.query = input.query.trim();
  } else {
    if (input.activity?.trim()) payload.activity = input.activity.trim();
    if (input.address?.trim()) payload.address = input.address.trim();
  }

  if (input.activity_code?.trim()) {
    payload.activity_code = input.activity_code.trim();
  }

  if (input.surface_m2 != null && input.surface_m2 > 0) {
    payload.surface_m2 = input.surface_m2;
  }

  const res = await fetch(`${backendUrl}/api/v1/territory`, {
    method: "POST",
    headers: await backendHeaders(),
    body: JSON.stringify(payload),
    cache: "no-store",
  });
  const data = await res.json().catch(() => null);
  console.log("[SERVER] activity:", JSON.stringify(data?.activity, null, 2));
  if (!res.ok) {
    const message =
      data?.error?.message ??
      (res.status === 404
        ? "No se pudo identificar la dirección ingresada."
        : res.status === 422
          ? "La consulta tiene un formato inválido o no se puede interpretar."
          : res.status === 429
            ? "Hay mucha demanda, probá de nuevo en unos segundos."
            : res.status === 502
              ? "El servicio de geocodificación no está disponible en este momento."
              : res.status === 503
                ? "El sistema no está disponible. Intentá de nuevo más tarde."
                : "Error al consultar el backend");

    const err = new Error(message) as Error & {
      code?: string;
      requestId?: string;
      details?: Record<string, unknown>;
      status?: number;
    };
    err.code = data?.error?.code;
    err.requestId = data?.error?.request_id;
    err.details = data?.error?.details;
    err.status = res.status;
    throw err;
  }
  return data;
}

function parseUsigJsonp(text: string): any {
  let value = text.trim().replace(/;$/, "").trim();
  if (value.startsWith("(") && value.endsWith(")")) {
    value = value.slice(1, -1).trim();
  }
  const jsonpMatch = value.match(/^[a-zA-Z0-9_$.]+\s*\(([\s\S]*)\)$/);
  if (jsonpMatch) {
    value = jsonpMatch[1].trim();
  }
  return JSON.parse(value);
}

async function fetchUsigPuerta(lat: number, lng: number): Promise<string | null> {
  try {
    const res = await fetch(
      `https://ws.usig.buenosaires.gob.ar/geocoder/2.2/reversegeocoding?x=${lng}&y=${lat}`,
      { cache: "no-store" }
    );
    if (!res.ok) return null;
    const text = await res.text();
    const data = parseUsigJsonp(text);
    const puerta = data?.puerta;
    if (typeof puerta === "string" && puerta.trim() && /\d+/.test(puerta)) {
      return puerta.replace(/,\s*CABA$/i, "").trim();
    }
  } catch {
    // ignorar y probar siguiente método
  }
  return null;
}

export async function reverseGeocodeCoordenadas(
  lat: number,
  lng: number
): Promise<string> {
  const puertaExacta = await fetchUsigPuerta(lat, lng);
  if (puertaExacta) return puertaExacta;

  const offsets = [
    [0.00014, 0],
    [-0.00014, 0],
    [0, 0.00014],
    [0, -0.00014],
    [0.00014, 0.00014],
    [-0.00014, -0.00014],
  ];
  for (const [dLat, dLng] of offsets) {
    const puertaVecina = await fetchUsigPuerta(lat + dLat, lng + dLng);
    if (puertaVecina) return puertaVecina;
  }

  try {
    const usigRes = await fetch(
      `https://servicios.usig.buenosaires.gob.ar/normalizar/?lng=${lng}&lat=${lat}`,
      { cache: "no-store" }
    );
    if (usigRes.ok) {
      const usigData = await usigRes.json();
      const candidatos: string[] = [
        usigData?.direccion,
        ...(Array.isArray(usigData?.direccionesNormalizadas)
          ? usigData.direccionesNormalizadas.map((d: any) => d?.direccion)
          : []),
      ].filter((d): d is string => typeof d === "string" && d.trim().length > 0);

      const conAltura = candidatos.find((dir) => /\d+/.test(dir));
      if (conAltura) return conAltura.replace(/,\s*CABA$/i, "").trim();
    }
  } catch {
    // Nominatim
  }

  try {
    const nomRes = await fetch(
      `https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${lat}&lon=${lng}&zoom=18&addressdetails=1&accept-language=es`,
      {
        headers: { "User-Agent": "SistemaGestionInteligente-CABA/1.0" },
        cache: "no-store",
      }
    );
    if (nomRes.ok) {
      const nomData = await nomRes.json();
      const road = nomData?.address?.road;
      const rawHouseNumber = String(nomData?.address?.house_number ?? "");
      const houseNumber = rawHouseNumber.match(/\d+/)?.[0];
      if (road && houseNumber) return `${road} ${houseNumber}`;
      if (road) return road;
    }
  } catch {
    // fallback
  }

  return `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
}

export type ChatChoice = {
  option_id: string
}

export type ChatClarificationOption = {
  option_id: string
  label: string
}

export type ChatResponse = {
  contract_version: string
  conversation_id: string
  state:
  | "collecting"
  | "needs_clarification"
  | "case_ready"
  | "out_of_scope"
  | "error"
  reply?: {
    text?: string
    notices?: Array<{ code: string; text: string }>
    citations?: Array<{ n: number; title: string; url: string }>
  }
  clarification?: {
    field?: string
    options?: ChatClarificationOption[]
    allow_free_text?: boolean
  } | null
  case?: any | null
  case_changed?: boolean
}

export async function enviarChatTerritorio(input: {
  conversation_id: string | null
  message: string
  choice: ChatChoice | null
}): Promise<ChatResponse> {
  // Usá BACKEND_URL (o API_BASE_URL si la tenés definida), y caé al host de Render si falta
  const baseUrl = (
    process.env.BACKEND_URL ||
    process.env.API_BASE_URL ||
    "https://sistema-gestion-inteligente.onrender.com"
  ).replace(/\/$/, "")

  const hacerPeticion = async (convId: string | null) => {
    const body: Record<string, unknown> = {
      message: input.message,
      choice: input.choice,
    }
    // Solo enviamos conversation_id si existe; si es null, lo omitimos
    if (convId) {
      body.conversation_id = convId
    }

    return fetch(`${baseUrl}/api/v1/chat`, {
      method: "POST",
      headers: await backendHeaders(),
      body: JSON.stringify(body),
      cache: "no-store",
    })
  }

  let res = await hacerPeticion(input.conversation_id)
  let data = await res.json().catch(() => null)

  // Si teníamos un conversation_id viejo/inexistente y devolvió 404, reintentamos iniciando uno nuevo
  if (res.status === 404 && input.conversation_id) {
    res = await hacerPeticion(null)
    data = await res.json().catch(() => null)
  }

  if (!res.ok) {
    throw new Error(
      data?.error?.message ||
      data?.reply?.text ||
      data?.message ||
      `Error HTTP ${res.status}`
    )
  }

  return data as ChatResponse
}
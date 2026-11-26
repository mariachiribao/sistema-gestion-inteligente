"use server";

import type {
  ActionResult,
  BackendError,
  CaseData,
  ChatResponse,
} from "../caso/contract";
import { backendHeaders } from "./backend";

/** URL del backend. Las server actions necesitan la URL completa. */
function backendUrl(): string {
  const url = process.env.BACKEND_URL || process.env.API_BASE_URL;
  if (!url) throw new Error("BACKEND_URL no configurada");
  return url.replace(/\/$/, "");
}

const MENSAJES_HTTP: Record<number, string> = {
  404: "No encontramos la consulta. Empezá una nueva.",
  422: "La consulta tiene un formato inválido o es demasiado larga.",
  429: "Hay mucha demanda, probá de nuevo en unos segundos.",
  502: "Un servicio externo no está disponible en este momento.",
  503: "El sistema no está disponible. Intentá de nuevo más tarde.",
};

/** Error del backend como dato: `{ error: { code, message, request_id, details } }` (API.md §7). */
async function leerError(res: Response): Promise<BackendError> {
  const data = await res.json().catch(() => null);
  const retryHeader = Number(res.headers.get("Retry-After"));
  const retryDetail = Number(data?.error?.details?.retry_after_seconds);
  return {
    code: data?.error?.code ?? `HTTP_${res.status}`,
    message: data?.error?.message ?? MENSAJES_HTTP[res.status] ?? "No pudimos completar la consulta.",
    status: res.status,
    requestId: data?.error?.request_id,
    retryAfterSeconds: Number.isFinite(retryDetail) && retryDetail > 0
      ? retryDetail
      : Number.isFinite(retryHeader) && retryHeader > 0 ? retryHeader : undefined,
  };
}

function errorDeRed(): BackendError {
  return {
    code: "NETWORK_ERROR",
    message: "No pudimos conectarnos con el servicio. Revisá tu conexión e intentá de nuevo.",
    status: 0,
  };
}

/**
 * Un mensaje del chat (POST /api/v1/chat). El historial lo guarda el servidor.
 * `conversation_id` inexistente (404): se empieza una conversación nueva.
 */
export async function enviarChat(input: {
  conversation_id: string | null;
  message: string;
  choice?: { option_id: string } | null;
}): Promise<ActionResult<ChatResponse>> {
  const enviar = async (conversationId: string | null) =>
    fetch(`${backendUrl()}/api/v1/chat`, {
      method: "POST",
      headers: await backendHeaders(),
      body: JSON.stringify({
        conversation_id: conversationId,
        message: input.message,
        choice: input.choice ?? null,
      }),
      cache: "no-store",
    });
  try {
    let res = await enviar(input.conversation_id);
    if (res.status === 404 && input.conversation_id) {
      res = await enviar(null);
    }
    if (!res.ok) return { ok: false, error: await leerError(res) };
    return { ok: true, data: (await res.json()) as ChatResponse };
  } catch {
    return { ok: false, error: errorDeRed() };
  }
}

/** Historial y último caso de una conversación (para restaurar al recargar). */
export async function obtenerConversacion(conversationId: string): Promise<
  ActionResult<{ conversation_id: string; state: ChatResponse["state"]; case: CaseData | null; case_fields?: ChatResponse["case_fields"] }>
> {
  try {
    const res = await fetch(`${backendUrl()}/api/v1/chat/${encodeURIComponent(conversationId)}`, {
      headers: await backendHeaders(),
      cache: "no-store",
    });
    if (!res.ok) return { ok: false, error: await leerError(res) };
    return { ok: true, data: await res.json() };
  } catch {
    return { ok: false, error: errorDeRed() };
  }
}

export type TerritoryInput = {
  activity?: string;
  address?: string;
  surface_m2?: number | null;
  activity_code?: string;
};

/**
 * Consulta territorial directa (sin chat). Sin caché en el servidor: el query_run_id
 * vive en el estado del cliente para no mezclar usuarios.
 */
export async function consultarTerritorio(input: TerritoryInput): Promise<ActionResult<CaseData>> {
  const payload: Record<string, unknown> = {
    // Polígono oficial de la parcela (territory.parcel.geometry).
    include_geometry: true,
  };
  if (input.activity?.trim()) payload.activity = input.activity.trim();
  if (input.address?.trim()) payload.address = input.address.trim();
  if (input.activity_code?.trim()) payload.activity_code = input.activity_code.trim();
  if (input.surface_m2 != null && input.surface_m2 > 0) payload.surface_m2 = input.surface_m2;
  try {
    const res = await fetch(`${backendUrl()}/api/v1/territory`, {
      method: "POST",
      headers: await backendHeaders(),
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    if (!res.ok) return { ok: false, error: await leerError(res) };
    return { ok: true, data: (await res.json()) as CaseData };
  } catch {
    return { ok: false, error: errorDeRed() };
  }
}

/** USIG a veces corta HTTPS (26/11/2026): si falla, se reintenta por HTTP (datos públicos, sin credenciales). */
let usigHttpHasta = 0; // estado técnico del worker (no datos de usuarios)

async function fetchUsig(url: string): Promise<Response> {
  const http = url.replace(/^https:/, "http:");
  if (Date.now() < usigHttpHasta) {
    return fetch(http, { cache: "no-store", signal: AbortSignal.timeout(8000) });
  }
  try {
    return await fetch(url, { cache: "no-store", signal: AbortSignal.timeout(5000) });
  } catch {
    usigHttpHasta = Date.now() + 10 * 60 * 1000;
    return fetch(http, { cache: "no-store", signal: AbortSignal.timeout(8000) });
  }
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
    const res = await fetchUsig(
      `https://ws.usig.buenosaires.gob.ar/geocoder/2.2/reversegeocoding?x=${lng}&y=${lat}`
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
    const usigRes = await fetchUsig(
      `https://servicios.usig.buenosaires.gob.ar/normalizar/?lng=${lng}&lat=${lat}`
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

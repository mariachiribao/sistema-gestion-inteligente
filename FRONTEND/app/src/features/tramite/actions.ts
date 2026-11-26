"use server";

import type { ActionResult, BackendError } from "../caso/contract";
import { backendHeaders } from "../main/backend";
import type { Expediente, ExpedienteUpdate, Flujo } from "./types";

/**
 * Server actions del expediente simulado. El token del expediente viaja en el encabezado
 * X-SGI-Case-Token desde el servidor del frontend; los errores vuelven como datos.
 */

const TOKEN_HEADER = "X-SGI-Case-Token";

function backendUrl(): string {
  const url = process.env.BACKEND_URL || process.env.API_BASE_URL;
  if (!url) throw new Error("BACKEND_URL no configurada");
  return url.replace(/\/$/, "");
}

async function leerError(res: Response): Promise<BackendError> {
  const data = await res.json().catch(() => null);
  const retry = Number(res.headers.get("Retry-After"));
  return {
    code: data?.error?.code ?? `HTTP_${res.status}`,
    message:
      data?.error?.details?.reason ??
      data?.error?.message ??
      (res.status === 429 ? "Hay mucha demanda, probá de nuevo en unos segundos." : "No pudimos completar la operación."),
    status: res.status,
    requestId: data?.error?.request_id,
    retryAfterSeconds: Number.isFinite(retry) && retry > 0 ? retry : undefined,
  };
}

async function llamar<T>(path: string, init: RequestInit & { token?: string | null; json?: unknown } = {}): Promise<ActionResult<T>> {
  try {
    const headers: Record<string, string> = await backendHeaders();
    if (init.token) headers[TOKEN_HEADER] = init.token;
    let body = init.body;
    if (init.json !== undefined) {
      body = JSON.stringify(init.json);
    } else if (body && typeof body !== "string") {
      delete headers["Content-Type"]; // multipart: fetch arma el boundary
    }
    const res = await fetch(`${backendUrl()}${path}`, { method: init.method ?? "GET", headers, body, cache: "no-store" });
    if (!res.ok) return { ok: false, error: await leerError(res) };
    if (res.status === 204) return { ok: true, data: null as T };
    return { ok: true, data: (await res.json()) as T };
  } catch {
    return { ok: false, error: { code: "NETWORK_ERROR", message: "No pudimos conectarnos con el servicio.", status: 0 } };
  }
}

export async function obtenerFlujo(): Promise<ActionResult<Flujo>> {
  return llamar<Flujo>("/api/v1/flows/ddrr_expres_1_5_3");
}

export async function crearExpediente(conversationId: string): Promise<ActionResult<Expediente>> {
  return llamar<Expediente>(`/api/v1/chat/${encodeURIComponent(conversationId)}/case-file`, { method: "POST" });
}

export async function obtenerExpediente(conversationId: string, token: string): Promise<ActionResult<Expediente>> {
  return llamar<Expediente>(`/api/v1/case-files/${encodeURIComponent(conversationId)}`, { token });
}

export async function actualizarExpediente(
  conversationId: string,
  token: string,
  cambios: ExpedienteUpdate
): Promise<ActionResult<Expediente>> {
  return llamar<Expediente>(`/api/v1/case-files/${encodeURIComponent(conversationId)}`, { method: "PATCH", token, json: cambios });
}

export async function subirDocumento(
  conversationId: string,
  token: string,
  archivo: { slot: string; nombre: string; tipo: string; base64: string }
): Promise<ActionResult<Expediente>> {
  // El archivo llega en base64 (argumento simple, sin depender de cómo Next serializa FormData)
  // y se reenvía al backend como multipart. Los archivos del kit pesan ~2 KB.
  let bytes: Uint8Array;
  try {
    bytes = Uint8Array.from(atob(archivo.base64), (c) => c.charCodeAt(0));
  } catch {
    bytes = new Uint8Array();
  }
  if (!bytes.length) {
    return { ok: false, error: { code: "FILE_REQUIRED", message: "Elegí un archivo del kit de muestra.", status: 422 } };
  }
  const fd = new FormData();
  fd.set("slot", archivo.slot);
  fd.set("file", new Blob([bytes as BlobPart], { type: archivo.tipo || "application/pdf" }), archivo.nombre || "documento.pdf");
  return llamar<Expediente>(`/api/v1/case-files/${encodeURIComponent(conversationId)}/documents`, {
    method: "POST",
    token,
    body: fd,
  });
}

export async function quitarDocumento(conversationId: string, token: string, slot: string): Promise<ActionResult<Expediente>> {
  return llamar<Expediente>(
    `/api/v1/case-files/${encodeURIComponent(conversationId)}/documents/${encodeURIComponent(slot)}`,
    { method: "DELETE", token }
  );
}

export async function presentarExpediente(conversationId: string, token: string): Promise<ActionResult<Expediente>> {
  return llamar<Expediente>(`/api/v1/case-files/${encodeURIComponent(conversationId)}/submit`, { method: "POST", token });
}

export async function cerrarExpediente(conversationId: string, token: string): Promise<ActionResult<null>> {
  return llamar<null>(`/api/v1/case-files/${encodeURIComponent(conversationId)}`, { method: "DELETE", token });
}

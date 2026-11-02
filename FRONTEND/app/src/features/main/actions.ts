"use server";

import OpenAI from "openai";

const groq = new OpenAI({
  apiKey: process.env.GROQ_TOKEN,
  baseURL: "https://api.groq.com/openai/v1",
});

// Caches en memoria
const parseCache = new Map<string, { actividad: string; direccion: string }>();
const territoryCache = new Map<string, any>();

export type ParseResult = {
  actividad: string;
  direccion: string;
  error?: string;
};

export async function parseWithGroq(texto: string): Promise<ParseResult> {
  if (!texto?.trim()) {
    return { actividad: "", direccion: "", error: "El texto está vacío" };
  }

  const key = texto.trim().toLowerCase();

  // Cache hit
  if (parseCache.has(key)) {
    return parseCache.get(key)!;
  }

  try {
    const completion = await groq.chat.completions.create({
      model: "qwen/qwen3.8-27b",
      temperature: 0.1,
      max_tokens: 120,
      response_format: { type: "json_object" },
      messages: [
        {
          role: "system",
          content: `Extraé actividad y dirección. Devolvé solo este JSON:
{"actividad":"tipo de negocio","direccion":"calle y número limpio"}

Reglas para la dirección:
- Sacá palabras como "al", "en", "número", etc.
- Formato: "Corrientes 5000" o "Av. Corrientes 5000"
- Sin "al" ni texto extra.`,
        },
        {
          role: "user",
          content: texto.trim(),
        },
      ],
    });

    const content = completion.choices[0]?.message?.content;
    if (!content) {
      return { actividad: "", direccion: "", error: "Sin respuesta de Groq" };
    }

    const parsed = JSON.parse(content);
    const result = {
      actividad: parsed.actividad?.trim() || "",
      direccion: parsed.direccion?.trim() || "",
    };

    parseCache.set(key, result);
    return result;
  } catch (err: any) {
    console.error("Error Groq:", err);
    return {
      actividad: "",
      direccion: "",
      error: err?.message || "Error al consultar Groq",
    };
  }
}

export async function consultarTerritorioConDatos(
  actividad: string,
  direccion: string
) {
  const key = `${actividad.toLowerCase()}|${direccion.toLowerCase()}`;

  // Cache hit
  if (territoryCache.has(key)) {
    return territoryCache.get(key);
  }

  const backendUrl = process.env.BACKEND_URL;
  if (!backendUrl) throw new Error("BACKEND_URL no configurada");

  const res = await fetch(`${backendUrl}/api/v1/territory`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      activity: actividad,
      address: direccion,
    }),
    cache: "no-store",
  });

  if (!res.ok) {
    let message = "Error al consultar el backend";

    switch (res.status) {
      case 404:
        message = "No se pudo identificar la dirección ingresada.";
        break;
      case 422:
        message = "La dirección tiene un formato inválido o no se puede interpretar.";
        break;
      case 502:
        message = "El servicio de geocodificación no está disponible en este momento.";
        break;
      case 503:
        message = "El sistema no está disponible. Intentá de nuevo más tarde.";
        break;
      default:
        try {
          const err = await res.json();
          console.log(res.status);
          message = err?.detail || err?.message || message;
        } catch {
          // ignore
        }
    }

    throw new Error(message);
  }

  const data = await res.json();
  territoryCache.set(key, data);
  return data;
}
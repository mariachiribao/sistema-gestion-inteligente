import { headers } from "next/headers";

/**
 * Encabezados para llamar al backend desde server actions.
 * Si SGI_BACKEND_PROXY_SECRET no está, solo manda Content-Type
 * y el backend usa el límite compartido por IP de Cloudflare.
 */
export async function backendHeaders(): Promise<Record<string, string>> {
  const result: Record<string, string> = {
    "Content-Type": "application/json",
  };

  const secret = process.env.SGI_BACKEND_PROXY_SECRET;
  if (secret) {
    const h = await headers();
    const ip =
      h.get("cf-connecting-ip") ??
      h.get("x-forwarded-for")?.split(",")[0]?.trim();

    if (ip) {
      result["X-SGI-Proxy-Token"] = secret;
      result["X-SGI-Client-IP"] = ip;
    }
  }

  return result;
}
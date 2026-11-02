"use server";

export async function queryOverpassAction(query: string) {
  const OVERPASS_TOKEN = process.env.OVERPASS_TOKEN;
  if (!OVERPASS_TOKEN) {
    throw new Error("Falta OVERPASS_TOKEN");
  }

  const OVERPASS_URL = `https://overpass.nextgis.com/my-${OVERPASS_TOKEN}/api/interpreter`;

  const response = await fetch(OVERPASS_URL, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: `data=${encodeURIComponent(query)}`,
    cache: "no-store",
  });

  const text = await response.text();

  if (!response.ok || text.trim().startsWith("<?xml") || text.trim().startsWith("<")) {
    if (text.includes("duplicate_query")) throw new Error("duplicate_query");
    console.error("[Overpass] Error:", text);
    throw new Error(`Overpass error (${response.status})`);
  }

  return JSON.parse(text);
}
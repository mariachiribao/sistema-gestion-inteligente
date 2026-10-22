import json
import psycopg
from typing import Optional
from app.core.config import settings

class GeocodingCacheRepository:
    def __init__(self):
        self.connection_string = settings.database_url

    async def get(self, query_key: str, provider: str) -> Optional[dict]:
        query = """
            SELECT input_address, normalized_street, street_code, height,
                   gkba_x, gkba_y, latitude, longitude, smp, resolved_parcel_id, 
                   response_json, status, source_version_id
            FROM public.geocoding_cache 
            WHERE query_key = %s AND provider = %s AND (expires_at IS NULL OR expires_at > NOW()) 
            LIMIT 1;
        """
        conn = await psycopg.AsyncConnection.connect(self.connection_string)
        async with conn:
            async with conn.cursor() as cur:
                await cur.execute(query, (query_key, provider))
                row = await cur.fetchone()
        if not row: 
            return None
            
        (input_address, normalized_street, street_code, height, gkba_x, gkba_y, 
         latitude, longitude, smp, resolved_parcel_id, response_json, status, source_version_id) = row
         
        return {
            "input_address": input_address or "", 
            "normalized_street": normalized_street or "", 
            "street_code": street_code, 
            "height": height,
            "gkba_x": float(gkba_x) if gkba_x else None, 
            "gkba_y": float(gkba_y) if gkba_y else None,
            "latitude": float(latitude) if latitude else None, 
            "longitude": float(longitude) if longitude else None,
            "smp": smp or "", 
            "resolved_parcel_id": resolved_parcel_id,
            "response_json": response_json if isinstance(response_json, dict) else json.loads(response_json if response_json else "{}"), 
            "status": status or "FOUND",
            "source_version_id": source_version_id
        }

    async def upsert(self, payload: dict, ttl_hours: int) -> None:
        response_json = payload.get("response_json", {})
        response_json_str = json.dumps(response_json) if isinstance(response_json, dict) else json.dumps({})
        
        query = """
            INSERT INTO public.geocoding_cache (
                query_key, provider, input_address, normalized_street, street_code, height, 
                gkba_x, gkba_y, latitude, longitude, smp, resolved_parcel_id, 
                response_json, expires_at, status, source_version_id, geom
            ) VALUES (
                %(query_key)s, %(provider)s, %(input_address)s, %(normalized_street)s, %(street_code)s, %(height)s, 
                %(gkba_x)s, %(gkba_y)s, %(latitude)s, %(longitude)s, %(smp)s, %(resolved_parcel_id)s, 
                %(response_json)s, NOW() + make_interval(hours => %(ttl_hours)s), %(status)s, %(source_version_id)s,
                ST_SetSRID(ST_MakePoint(%(longitude)s, %(latitude)s), 4326)
            ) 
            ON CONFLICT (query_key, provider) DO UPDATE SET 
                input_address = EXCLUDED.input_address, 
                normalized_street = EXCLUDED.normalized_street, 
                street_code = EXCLUDED.street_code, 
                height = EXCLUDED.height, 
                gkba_x = EXCLUDED.gkba_x, 
                gkba_y = EXCLUDED.gkba_y, 
                latitude = EXCLUDED.latitude, 
                longitude = EXCLUDED.longitude, 
                smp = EXCLUDED.smp, 
                resolved_parcel_id = EXCLUDED.resolved_parcel_id, 
                response_json = EXCLUDED.response_json, 
                expires_at = EXCLUDED.expires_at, 
                status = EXCLUDED.status, 
                source_version_id = EXCLUDED.source_version_id,
                geom = EXCLUDED.geom;
        """
        params = {
            "query_key": payload.get("query_key"),
            "provider": payload.get("provider", "usig"),
            "input_address": payload.get("input_address", ""), 
            "normalized_street": payload.get("normalized_street", ""), 
            "street_code": payload.get("street_code"), 
            "height": payload.get("height"),
            "gkba_x": float(payload.get("gkba_x")) if payload.get("gkba_x") is not None else None, 
            "gkba_y": float(payload.get("gkba_y")) if payload.get("gkba_y") is not None else None, 
            "latitude": float(payload.get("latitude")) if payload.get("latitude") is not None else None, 
            "longitude": float(payload.get("longitude")) if payload.get("longitude") is not None else None,
            "smp": payload.get("smp", ""), 
            "resolved_parcel_id": payload.get("resolved_parcel_id"), 
            "response_json": response_json_str, 
            "status": payload.get("status", "FOUND"), 
            "source_version_id": payload.get("source_version_id", 1),
            "ttl_hours": ttl_hours
        }
        
        conn = await psycopg.AsyncConnection.connect(self.connection_string)
        async with conn:
            async with conn.cursor() as cur:
                await cur.execute(query, params)

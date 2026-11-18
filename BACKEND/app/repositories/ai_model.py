"""Modelos de IA registrados (ai_models): referencia para auditoría y para filtrar embeddings."""

from app.core.database import connection


class AIModelRepository:
    def __init__(self) -> None:
        self._cache: dict[tuple[str, str, str], int] = {}

    async def id_for(self, provider: str, model_name: str, model_type: str) -> int | None:
        """ID de un modelo activo, o None si no está registrado (p. ej. corpus sin ingerir)."""
        key = (provider, model_name, model_type)
        if key in self._cache:
            return self._cache[key]
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                SELECT id FROM ai_models
                WHERE provider = %s AND model_name = %s AND model_type = %s AND is_active = TRUE
                LIMIT 1
                """,
                key,
            )
            row = await cur.fetchone()
        if row:
            self._cache[key] = row[0]
        return row[0] if row else None

    async def ensure(self, provider: str, model_name: str, model_type: str, dimension: int | None = None) -> int:
        """Registra el modelo si no existe (p. ej. el modelo de chat que respondió) y devuelve su ID."""
        key = (provider, model_name, model_type)
        if key in self._cache:
            return self._cache[key]
        async with connection() as conn, conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO ai_models (provider, model_name, model_type, dimension, is_active)
                VALUES (%s, %s, %s, %s, TRUE)
                ON CONFLICT (provider, model_name, model_type) DO UPDATE SET is_active = TRUE
                RETURNING id
                """,
                (*key, dimension),
            )
            model_id = (await cur.fetchone())[0]
        self._cache[key] = model_id
        return model_id

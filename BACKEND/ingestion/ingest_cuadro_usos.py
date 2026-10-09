"""Ingiere el Cuadro de Usos del Suelo N.º 3.3 al modelo mínimo del MVP."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

from app.core.database import close_sync_pool, open_sync_pool, sync_connection
from app.repositories.activity import normalize_activity
from app.services.urban_uses import parse_use_rule

SOURCE_CODE = "codigo_urbanistico"
SOURCE_NAME = "Código Urbanístico"
PUBLISHER = "Gobierno de la Ciudad de Buenos Aires"
SOURCE_URL = "https://data.buenosaires.gob.ar/dataset/codigo-urbanistico"
RESOURCE_URL = (
    "https://data.buenosaires.gob.ar/sl/dataset/codigo-urbanistico/"
    "resource/46506c7b-8d44-45fd-9aa2-d4ae377842b3"
)
VERSION_LABEL = "2024-12-31"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json_path", type=Path)
    parser.add_argument("--version-label", default=VERSION_LABEL)
    parser.add_argument("--effective-from", default=VERSION_LABEL)
    return parser.parse_args()


def get_or_create_source(cur: Any) -> int:
    cur.execute(
        """
        INSERT INTO sources(code, name, publisher, canonical_url)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT(code) DO UPDATE SET
            name = EXCLUDED.name,
            publisher = EXCLUDED.publisher,
            canonical_url = EXCLUDED.canonical_url
        RETURNING id
        """,
        (SOURCE_CODE, SOURCE_NAME, PUBLISHER, SOURCE_URL),
    )
    return int(cur.fetchone()[0])


def get_or_create_version(
    cur: Any,
    source_id: int,
    version_label: str,
    input_checksum: str,
    effective_from: str,
) -> int:
    cur.execute(
        """
        UPDATE source_versions
        SET status = 'superseded'
        WHERE source_id = %s
          AND status = 'active'
          AND version_label <> %s
        """,
        (source_id, version_label),
    )
    cur.execute(
        """
        INSERT INTO source_versions(
            source_id,
            version_label,
            checksum_sha256,
            published_at,
            effective_from,
            status
        )
        VALUES (%s, %s, %s, %s, %s, 'active')
        ON CONFLICT(source_id, version_label) DO UPDATE SET
            checksum_sha256 = EXCLUDED.checksum_sha256,
            published_at = EXCLUDED.published_at,
            effective_from = EXCLUDED.effective_from,
            status = 'active'
        RETURNING id
        """,
        (
            source_id,
            version_label,
            input_checksum,
            date.fromisoformat(version_label),
            date.fromisoformat(effective_from),
        ),
    )
    return int(cur.fetchone()[0])


def save_resource(cur: Any, source_version_id: int, checksum: str, size_bytes: int) -> None:
    cur.execute(
        """
        INSERT INTO source_resources(
            source_version_id,
            resource_type,
            uri,
            mime_type,
            checksum_sha256,
            size_bytes,
            retrieved_at
        )
        VALUES (%s, 'dataset', %s, 'application/json', %s, %s, NOW())
        ON CONFLICT(source_version_id, uri) DO UPDATE SET
            mime_type = EXCLUDED.mime_type,
            checksum_sha256 = EXCLUDED.checksum_sha256,
            size_bytes = EXCLUDED.size_bytes,
            retrieved_at = EXCLUDED.retrieved_at
        """,
        (source_version_id, RESOURCE_URL, checksum, size_bytes),
    )


def upsert_activities_and_rules(
    cur: Any,
    data: dict[str, Any],
    source_version_id: int,
) -> tuple[int, int]:
    rubros = data.get("rubros")
    if not isinstance(rubros, list) or not rubros:
        raise ValueError("El JSON no contiene un array rubros con datos.")

    cur.execute("DELETE FROM activity_use_rules WHERE source_version_id = %s", (source_version_id,))

    activity_count = 0
    rule_count = 0
    for item in rubros:
        code = str(item["cod"]).strip()
        name = str(item["rubro"]).strip()
        category = str(item.get("categoria") or "").strip() or None

        cur.execute(
            """
            INSERT INTO activities(
                code, name, category, source_version_id, mapping_status
            )
            VALUES (%s, %s, %s, %s, 'official')
            ON CONFLICT(code) DO UPDATE SET
                name = EXCLUDED.name,
                category = EXCLUDED.category,
                source_version_id = EXCLUDED.source_version_id,
                mapping_status = 'official'
            RETURNING id
            """,
            (code, name, category, source_version_id),
        )
        activity_id = int(cur.fetchone()[0])
        activity_count += 1

        normalized = normalize_activity(name)
        cur.execute(
            """
            INSERT INTO activity_aliases(
                activity_id, alias, normalized_alias, status, source_version_id
            )
            VALUES (%s, %s, %s, 'official', %s)
            ON CONFLICT(activity_id, normalized_alias) DO UPDATE SET
                alias = EXCLUDED.alias,
                status = 'official',
                source_version_id = EXCLUDED.source_version_id
            """,
            (activity_id, name, normalized, source_version_id),
        )

        zones = item.get("zonas") or {}
        for zone in (1, 2, 3, 4):
            zone_payload = zones.get(str(zone))
            if not isinstance(zone_payload, dict):
                continue
            raw_value = str(zone_payload.get("valor") or "").strip()
            parsed = parse_use_rule(raw_value)
            cur.execute(
                """
                INSERT INTO activity_use_rules(
                    activity_id,
                    source_version_id,
                    mixtura,
                    raw_value,
                    status,
                    max_surface_m2,
                    exceeds_max_requires_council,
                    requires_street_width_min_m,
                    requires_frontage_min_m,
                    requires_frontage_max_m,
                    min_surface_m2,
                    special_condition
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT(activity_id, mixtura) DO UPDATE SET
                    source_version_id = EXCLUDED.source_version_id,
                    raw_value = EXCLUDED.raw_value,
                    status = EXCLUDED.status,
                    max_surface_m2 = EXCLUDED.max_surface_m2,
                    exceeds_max_requires_council = EXCLUDED.exceeds_max_requires_council,
                    requires_street_width_min_m = EXCLUDED.requires_street_width_min_m,
                    requires_frontage_min_m = EXCLUDED.requires_frontage_min_m,
                    requires_frontage_max_m = EXCLUDED.requires_frontage_max_m,
                    min_surface_m2 = EXCLUDED.min_surface_m2,
                    special_condition = EXCLUDED.special_condition
                """,
                (
                    activity_id,
                    source_version_id,
                    zone,
                    raw_value,
                    parsed.status,
                    parsed.max_surface_m2,
                    parsed.exceeds_max_requires_council,
                    parsed.requires_street_width_min_m,
                    parsed.requires_frontage_min_m,
                    parsed.requires_frontage_max_m,
                    parsed.min_surface_m2,
                    parsed.special_condition,
                ),
            )
            rule_count += 1

    return activity_count, rule_count


def main() -> None:
    args = parse_args()
    if not args.json_path.is_file():
        raise SystemExit(f"No existe el archivo: {args.json_path}")

    with args.json_path.open(encoding="utf-8") as stream:
        data = json.load(stream)

    checksum = sha256(args.json_path)
    open_sync_pool()
    try:
        with sync_connection() as conn, conn.cursor() as cur:
            source_id = get_or_create_source(cur)
            source_version_id = get_or_create_version(
                cur,
                source_id,
                args.version_label,
                checksum,
                args.effective_from,
            )
            save_resource(cur, source_version_id, checksum, args.json_path.stat().st_size)
            activities, rules = upsert_activities_and_rules(
                cur, data, source_version_id
            )
            conn.commit()
    finally:
        close_sync_pool()

    print(f"Source version: {source_version_id}")
    print(f"Actividades procesadas: {activities}")
    print(f"Reglas procesadas: {rules}")
    print(f"SHA256 input: {checksum}")


if __name__ == "__main__":
    main()

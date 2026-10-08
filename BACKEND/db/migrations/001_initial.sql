BEGIN;

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS unaccent;

CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY,applied_at TIMESTAMPTZ NOT NULL DEFAULT now());

CREATE TABLE IF NOT EXISTS sources(
  id BIGSERIAL PRIMARY KEY,code TEXT NOT NULL UNIQUE,name TEXT NOT NULL,publisher TEXT,canonical_url TEXT,description TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS source_versions(
  id BIGSERIAL PRIMARY KEY,source_id BIGINT NOT NULL REFERENCES sources(id),version_label TEXT NOT NULL,
  checksum_sha256 TEXT,published_at DATE,effective_from DATE,effective_to DATE,
  status TEXT NOT NULL DEFAULT 'ingested' CHECK(status IN('ingested','active','superseded','invalid')),
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,created_at TIMESTAMPTZ NOT NULL DEFAULT now(),UNIQUE(source_id,version_label)
);

CREATE TABLE IF NOT EXISTS source_resources(
  id BIGSERIAL PRIMARY KEY,source_version_id BIGINT NOT NULL REFERENCES source_versions(id) ON DELETE CASCADE,
  resource_type TEXT NOT NULL,uri TEXT NOT NULL,checksum_sha256 TEXT,retrieved_at TIMESTAMPTZ,metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS ai_models(
  id BIGSERIAL PRIMARY KEY,provider TEXT NOT NULL,model_name TEXT NOT NULL,
  model_type TEXT NOT NULL CHECK(model_type IN('embedding','chat','reranker')),
  dimension INTEGER,is_active BOOLEAN NOT NULL DEFAULT FALSE,metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  UNIQUE(provider,model_name,model_type)
);

CREATE TABLE IF NOT EXISTS geocoding_cache(
  id BIGSERIAL PRIMARY KEY,query_key TEXT NOT NULL,input_address TEXT NOT NULL,normalized_street TEXT,street_code INTEGER,height INTEGER,
  gkba_x DOUBLE PRECISION,gkba_y DOUBLE PRECISION,latitude DOUBLE PRECISION,longitude DOUBLE PRECISION,smp TEXT,
  provider TEXT NOT NULL,provider_version TEXT,useful_data JSONB NOT NULL DEFAULT '{}'::jsonb,
  adjacent_streets JSONB NOT NULL DEFAULT '[]'::jsonb,reverse_geocoding JSONB NOT NULL DEFAULT '{}'::jsonb,
  response_json JSONB NOT NULL DEFAULT '{}'::jsonb,fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),expires_at TIMESTAMPTZ,
  UNIQUE(query_key,provider)
);
CREATE INDEX IF NOT EXISTS ix_geocoding_smp ON geocoding_cache(smp);

CREATE TABLE IF NOT EXISTS parcels(
  id BIGSERIAL PRIMARY KEY,smp TEXT NOT NULL UNIQUE,geometry geometry(MultiPolygon,4326),
  source_version_id BIGINT REFERENCES source_versions(id),attributes JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_parcels_smp ON parcels(smp);
CREATE INDEX IF NOT EXISTS ix_parcels_geometry ON parcels USING GIST(geometry);

CREATE TABLE IF NOT EXISTS urban_parcel_rules(
  id BIGSERIAL PRIMARY KEY,smp TEXT NOT NULL,seccion TEXT,manzana TEXT,parcela TEXT,
  uni_edif_1 NUMERIC,uni_edif_2 NUMERIC,uni_edif_3 NUMERIC,uni_edif_4 NUMERIC,
  uso_1 INTEGER,uso_2 INTEGER,uso_3 INTEGER,dist_1_grp TEXT,dist_1_esp TEXT,dist_2_grp TEXT,dist_2_esp TEXT,
  dist_3_grp TEXT,dist_3_esp TEXT,dist_4_grp TEXT,dist_4_esp TEXT,zona_1 TEXT,zona_2 TEXT,anac TEXT,ci_digital TEXT,
  rh TEXT,lep TEXT,ensanche TEXT,apertura TEXT,catalogado TEXT,tipo_mza TEXT,rivolta TEXT,barrio TEXT,comuna INTEGER,
  plano_l NUMERIC,plano_l_ob TEXT,dist_cpu_1 TEXT,dist_cpu_2 TEXT,fot_em_1 TEXT,fot_em_2 TEXT,fot_pl_1 TEXT,fot_pl_2 TEXT,
  fot_sl_1 TEXT,fot_sl_2 TEXT,cpu_base TEXT,ae_fot_bas TEXT,cpu_obs TEXT,alicuota NUMERIC,inc_uva_21 NUMERIC,sm TEXT,
  adps TEXT,memo TEXT,microcentr TEXT,source_version_id BIGINT NOT NULL REFERENCES source_versions(id),raw JSONB NOT NULL DEFAULT '{}'::jsonb,
  UNIQUE(source_version_id,smp)
);
CREATE INDEX IF NOT EXISTS ix_urban_smp ON urban_parcel_rules(smp);

CREATE TABLE IF NOT EXISTS land_use_observations(
  id BIGSERIAL PRIMARY KEY,objectid BIGINT,smp TEXT NOT NULL,barrio TEXT,tipo1 TEXT,tipo2 TEXT,estado TEXT,pisos TEXT,gp_q TEXT,
  obs TEXT,calle TEXT,puerta TEXT,unificado TEXT,smp_idem TEXT,anio INTEGER,geometry geometry(Point,4326),source_version_id BIGINT NOT NULL REFERENCES source_versions(id),
  raw JSONB NOT NULL DEFAULT '{}'::jsonb,created_at TIMESTAMPTZ NOT NULL DEFAULT now(),UNIQUE(source_version_id,objectid)
);
CREATE INDEX IF NOT EXISTS ix_land_use_smp ON land_use_observations(smp);
CREATE INDEX IF NOT EXISTS ix_land_use_geometry ON land_use_observations USING GIST(geometry);

CREATE TABLE IF NOT EXISTS activities(
  id BIGSERIAL PRIMARY KEY,code TEXT NOT NULL UNIQUE,name TEXT NOT NULL,category TEXT,
  mapping_status TEXT NOT NULL DEFAULT 'official' CHECK(mapping_status IN('official','provisional','deprecated')),
  source_version_id BIGINT REFERENCES source_versions(id),metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS activity_aliases(
  id BIGSERIAL PRIMARY KEY,activity_id BIGINT NOT NULL REFERENCES activities(id) ON DELETE CASCADE,alias TEXT NOT NULL,
  normalized_alias TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'provisional' CHECK(status IN('official','provisional','deprecated')),
  source_version_id BIGINT REFERENCES source_versions(id),notes TEXT,UNIQUE(activity_id,normalized_alias)
);
CREATE INDEX IF NOT EXISTS ix_activity_alias ON activity_aliases USING GIN(normalized_alias gin_trgm_ops);

CREATE TABLE IF NOT EXISTS procedures(
  id BIGSERIAL PRIMARY KEY,code TEXT NOT NULL UNIQUE,name TEXT NOT NULL,description TEXT,source_version_id BIGINT REFERENCES source_versions(id),metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE TABLE IF NOT EXISTS activity_procedures(
  id BIGSERIAL PRIMARY KEY,activity_id BIGINT NOT NULL REFERENCES activities(id) ON DELETE CASCADE,
  procedure_id BIGINT NOT NULL REFERENCES procedures(id) ON DELETE CASCADE,source_version_id BIGINT NOT NULL REFERENCES source_versions(id),
  priority INTEGER NOT NULL DEFAULT 100,notes TEXT,UNIQUE(activity_id,procedure_id,source_version_id)
);

CREATE TABLE IF NOT EXISTS procedure_rules(
  id BIGSERIAL PRIMARY KEY,activity_procedure_id BIGINT REFERENCES activity_procedures(id) ON DELETE CASCADE,
  procedure_id BIGINT REFERENCES procedures(id) ON DELETE CASCADE,source_version_id BIGINT NOT NULL REFERENCES source_versions(id),
  rule_type TEXT NOT NULL,priority INTEGER NOT NULL DEFAULT 100,min_surface_m2 NUMERIC,max_surface_m2 NUMERIC,
  conditions JSONB NOT NULL DEFAULT '{}'::jsonb,rationale TEXT,active BOOLEAN NOT NULL DEFAULT TRUE,
  CHECK(activity_procedure_id IS NOT NULL OR procedure_id IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS procedure_requirements(
  id BIGSERIAL PRIMARY KEY,procedure_id BIGINT NOT NULL REFERENCES procedures(id) ON DELETE CASCADE,requirement_code TEXT,
  title TEXT NOT NULL,description TEXT,conditional BOOLEAN NOT NULL DEFAULT FALSE,conditions JSONB NOT NULL DEFAULT '{}'::jsonb,source_version_id BIGINT REFERENCES source_versions(id)
);
CREATE TABLE IF NOT EXISTS procedure_documents(
  id BIGSERIAL PRIMARY KEY,procedure_id BIGINT NOT NULL REFERENCES procedures(id) ON DELETE CASCADE,document_code TEXT,
  title TEXT NOT NULL,description TEXT,conditional BOOLEAN NOT NULL DEFAULT FALSE,conditions JSONB NOT NULL DEFAULT '{}'::jsonb,source_version_id BIGINT REFERENCES source_versions(id)
);
CREATE TABLE IF NOT EXISTS procedure_steps(
  id BIGSERIAL PRIMARY KEY,procedure_id BIGINT NOT NULL REFERENCES procedures(id) ON DELETE CASCADE,step_order INTEGER NOT NULL,
  title TEXT NOT NULL,description TEXT,source_version_id BIGINT REFERENCES source_versions(id),UNIQUE(procedure_id,step_order)
);

CREATE TABLE IF NOT EXISTS documents(
  id BIGSERIAL PRIMARY KEY,source_version_id BIGINT NOT NULL REFERENCES source_versions(id),document_key TEXT NOT NULL,title TEXT NOT NULL,
  uri TEXT,mime_type TEXT,page_count INTEGER,checksum_sha256 TEXT,metadata JSONB NOT NULL DEFAULT '{}'::jsonb,UNIQUE(source_version_id,document_key)
);
CREATE TABLE IF NOT EXISTS document_chunks(
  id BIGSERIAL PRIMARY KEY,document_id BIGINT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,chunk_index INTEGER NOT NULL,
  content TEXT NOT NULL,heading_path TEXT,page_from INTEGER,page_to INTEGER,metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  content_tsv TSVECTOR GENERATED ALWAYS AS (to_tsvector('spanish',content)) STORED,embedding VECTOR(1024),
  embedding_model_id BIGINT REFERENCES ai_models(id),embedded_at TIMESTAMPTZ,UNIQUE(document_id,chunk_index)
);
CREATE INDEX IF NOT EXISTS ix_chunks_tsv ON document_chunks USING GIN(content_tsv);
CREATE INDEX IF NOT EXISTS ix_chunks_embedding ON document_chunks USING HNSW(embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS ix_chunks_metadata ON document_chunks USING GIN(metadata);

CREATE TABLE IF NOT EXISTS query_runs(
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),request_id UUID,question TEXT NOT NULL,activity_input TEXT,normalized_activity TEXT,address_input TEXT,
  normalized_address TEXT,street_code INTEGER,latitude DOUBLE PRECISION,longitude DOUBLE PRECISION,smp TEXT,
  chat_model_id BIGINT REFERENCES ai_models(id),embedding_model_id BIGINT REFERENCES ai_models(id),status TEXT NOT NULL CHECK(status IN('started','completed','partial','failed')),
  response_text TEXT,error_code TEXT,error_message TEXT,metadata JSONB NOT NULL DEFAULT '{}'::jsonb,started_at TIMESTAMPTZ NOT NULL DEFAULT now(),completed_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_query_runs_started ON query_runs(started_at DESC);

CREATE TABLE IF NOT EXISTS query_evidence(
  id BIGSERIAL PRIMARY KEY,query_run_id UUID NOT NULL REFERENCES query_runs(id) ON DELETE CASCADE,evidence_type TEXT NOT NULL,
  reference_key TEXT NOT NULL,document_chunk_id BIGINT REFERENCES document_chunks(id),score DOUBLE PRECISION,
  source_version_id BIGINT REFERENCES source_versions(id),metadata JSONB NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS ix_query_evidence_query ON query_evidence(query_run_id);

-- Fuentes base del MVP
INSERT INTO sources(code,name,publisher,canonical_url,description) VALUES
('usig','USIG','Gobierno de la Ciudad de Buenos Aires','https://ws.usig.buenosaires.gob.ar','Normalización, geocodificación, SMP, datos útiles y reverse geocoding.'),
('codigo_urbanistico','Código Urbanístico','Gobierno de la Ciudad de Buenos Aires','https://data.buenosaires.gob.ar/','Normativa y datos urbanísticos.'),
('rus_2022_2024','Relevamiento de Usos del Suelo 2022-2024','Gobierno de la Ciudad de Buenos Aires','https://data.buenosaires.gob.ar/','Información observacional de usos y actividades.'),
('resolucion_96_agc_25','Resolución 96/AGC/25','Agencia Gubernamental de Control',NULL,'Tramitación de actividades económicas.')
ON CONFLICT(code) DO NOTHING;

INSERT INTO source_versions(source_id,version_label,status,metadata)
SELECT id,'rest','active','{"kind":"api"}'::jsonb FROM sources WHERE code='usig'
ON CONFLICT(source_id,version_label) DO NOTHING;
INSERT INTO source_versions(source_id,version_label,published_at,status,metadata)
SELECT id,'2024-12-31',DATE '2024-12-31','ingested','{"kind":"normative"}'::jsonb FROM sources WHERE code='codigo_urbanistico'
ON CONFLICT(source_id,version_label) DO NOTHING;
INSERT INTO source_versions(source_id,version_label,status,metadata)
SELECT id,'2022-2024','ingested','{"kind":"observational"}'::jsonb FROM sources WHERE code='rus_2022_2024'
ON CONFLICT(source_id,version_label) DO NOTHING;
INSERT INTO source_versions(source_id,version_label,published_at,effective_from,status,metadata)
SELECT id,'2025-03-14',DATE '2025-03-14',DATE '2025-03-14','active','{"resolution":"96/AGC/25"}'::jsonb FROM sources WHERE code='resolucion_96_agc_25'
ON CONFLICT(source_id,version_label) DO NOTHING;

INSERT INTO ai_models(provider,model_name,model_type,dimension,is_active) VALUES
('ollama','bge-m3','embedding',1024,true),('ollama','qwen3:8b','chat',NULL,true)
ON CONFLICT(provider,model_name,model_type) DO NOTHING;

INSERT INTO procedures(code,name,description,source_version_id)
SELECT x.code,x.name,x.description,sv.id FROM (VALUES
('DDRR_E','Declaración Responsable Exprés','Procedimiento de Declaración Responsable Exprés.'),
('DDRR_S_P','Declaración Responsable Sin Plano','Procedimiento de Declaración Responsable sin plano.'),
('DDRR_C_P','Declaración Responsable Con Plano','Procedimiento de Declaración Responsable con plano.'),
('LICENCIA','Licencia','Procedimiento de licencia.')
) x(code,name,description)
CROSS JOIN (SELECT id FROM source_versions WHERE version_label='2025-03-14' AND source_id=(SELECT id FROM sources WHERE code='resolucion_96_agc_25')) sv
ON CONFLICT(code) DO NOTHING;

INSERT INTO activities(code,name,category,source_version_id,mapping_status)
SELECT '1.5','Alimentación en general y gastronomía','1. COMERCIAL',sv.id,'official'
FROM source_versions sv WHERE version_label='2025-03-14' AND source_id=(SELECT id FROM sources WHERE code='resolucion_96_agc_25')
ON CONFLICT(code) DO NOTHING;

INSERT INTO activity_aliases(activity_id,alias,normalized_alias,status,source_version_id,notes)
SELECT a.id,'cafetería','cafeteria','provisional',sv.id,'Alias del MVP; debe mantenerse revisable.'
FROM activities a CROSS JOIN (SELECT id FROM source_versions WHERE version_label='2025-03-14' AND source_id=(SELECT id FROM sources WHERE code='resolucion_96_agc_25')) sv
WHERE a.code='1.5' AND NOT EXISTS(SELECT 1 FROM activity_aliases WHERE activity_id=a.id AND normalized_alias='cafeteria');

INSERT INTO activity_procedures(activity_id,procedure_id,source_version_id,priority,notes)
SELECT a.id,p.id,sv.id,10,'Asociación inicial del vertical slice.'
FROM activities a JOIN procedures p ON p.code='DDRR_C_P'
CROSS JOIN (SELECT id FROM source_versions WHERE version_label='2025-03-14' AND source_id=(SELECT id FROM sources WHERE code='resolucion_96_agc_25')) sv
WHERE a.code='1.5'
ON CONFLICT(activity_id,procedure_id,source_version_id) DO NOTHING;

INSERT INTO procedure_rules(procedure_id,source_version_id,rule_type,priority,max_surface_m2,conditions,rationale)
SELECT p.id,sv.id,'eligibility',10,200,'{"requires_no_excluded_complex":true}'::jsonb,'Condición documentada para DDRR-E; no implica que 1.5 quede automáticamente en DDRR-E.'
FROM procedures p CROSS JOIN (SELECT id FROM source_versions WHERE version_label='2025-03-14' AND source_id=(SELECT id FROM sources WHERE code='resolucion_96_agc_25')) sv
WHERE p.code='DDRR_E' AND NOT EXISTS(SELECT 1 FROM procedure_rules WHERE procedure_id=p.id AND rule_type='eligibility' AND source_version_id=sv.id);

-- Geocodificación verificada previamente para el caso piloto. SMP permanece NULL hasta resolverse realmente.
INSERT INTO geocoding_cache(query_key,input_address,normalized_street,street_code,height,gkba_x,gkba_y,latitude,longitude,smp,provider,provider_version,useful_data,adjacent_streets,response_json)
VALUES('corrientes|2500','Corrientes 2500','CORRIENTES AV.',3174,2500,105624.672339,102713.658996,-34.604792,-58.401981,NULL,'USIG','rest+geocoder2.2',
'{"comuna":"Comuna 3","barrio":"Balvanera","seccion_catastral":"09"}'::jsonb,
'[{"Codigo":"12065","Nombre":"LARREA"},{"Codigo":"1147","Nombre":"AZCUENAGA"}]'::jsonb,
'{"verified":true}'::jsonb)
ON CONFLICT(query_key,provider) DO NOTHING;

INSERT INTO schema_migrations(version) VALUES(1) ON CONFLICT DO NOTHING;
COMMIT;

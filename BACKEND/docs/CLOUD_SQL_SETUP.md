# Google Cloud SQL — Gestión Inteligente

Guía para montar la base del MVP en Cloud SQL para PostgreSQL y usarla desde el equipo local mediante Cloud SQL Auth Proxy.

## 1. Arquitectura de esta fase

```text
PC de desarrollo
  ├── FastAPI :8000
  ├── Ollama :11434
  └── Cloud SQL Auth Proxy :5432
                 │
                 ▼
       Cloud SQL PostgreSQL
         ├── PostGIS
         ├── pgvector
         ├── pg_trgm
         ├── pgcrypto
         └── unaccent
```

Para desarrollo local, el proxy evita exponer directamente las credenciales de conexión de PostgreSQL a una IP pública y proporciona un canal autenticado/cifrado. Google recomienda Cloud SQL Auth Proxy para este tipo de conexión. Ver documentación oficial: https://cloud.google.com/sql/docs/postgres/connect-auth-proxy

Para producción en Google Cloud, el backend debería usar una ruta privada/VPC cuando la arquitectura lo permita.

## 2. Elegir versión de PostgreSQL

Usar PostgreSQL 17 para este MVP.

Cloud SQL soporta PostGIS para sus versiones principales y pgvector 0.8.5 en PostgreSQL 13 y posteriores. La combinación usada por el proyecto (`postgis` + `vector`) es, por tanto, compatible con PostgreSQL 17. Fuente oficial: https://cloud.google.com/sql/docs/postgres/extensions

## 3. Crear el proyecto y habilitar la API

Necesitás un proyecto de Google Cloud con billing habilitado.

```bash
gcloud config set project PROJECT_ID
gcloud services enable sqladmin.googleapis.com
```

Para crear/administrar la instancia se requiere el rol Cloud SQL Admin o permisos equivalentes. Para utilizar el Auth Proxy, la identidad que lo ejecuta necesita `Cloud SQL Client` (`roles/cloudsql.client`).

## 4. Crear la instancia

Para este MVP/staging:

- PostgreSQL 17.
- Una sola zona inicialmente.
- SSD.
- Crecimiento automático de almacenamiento.
- Backups automáticos habilitados.
- PITR habilitado.
- HA regional: dejar para producción si el presupuesto/criticidad lo requiere.
- Conexión pública habilitada solo para facilitar el acceso del Auth Proxy desde el entorno local, salvo que la organización ya tenga una VPN/VPC preparada.

En la consola: **Cloud SQL → Crear instancia → PostgreSQL**.

Google documenta la creación de instancias y las opciones de IP privada/pública aquí: https://cloud.google.com/sql/docs/postgres/create-instance

## 5. Crear la base

Una instancia nueva ya tiene la base `postgres`. Crear:

```bash
gcloud sql databases create gestion_inteligente --instance=INSTANCE_NAME
```

También puede hacerse desde **Cloud SQL → Bases de datos → Crear base de datos**.

Fuente: https://cloud.google.com/sql/docs/postgres/create-manage-databases

## 6. Configurar usuarios

### 6.1 Usuario administrador

`postgres` se usa solo para bootstrap/migraciones iniciales. No debe ser el usuario de la API.

Para ejecutar las primeras migraciones podés usar **Cloud SQL Studio** desde la consola o una conexión mediante Auth Proxy/`psql`. Cloud SQL Studio permite ejecutar SQL sobre la instancia desde el navegador; el usuario debe tener permisos suficientes para crear las extensiones requeridas.

### 6.2 Rol de runtime

Conectado como `postgres`, crear un rol sin login para permisos de aplicación:

```sql
CREATE ROLE gestion_app_runtime NOLOGIN;

GRANT USAGE ON SCHEMA public TO gestion_app_runtime;

GRANT SELECT, INSERT, UPDATE, DELETE
ON ALL TABLES IN SCHEMA public
TO gestion_app_runtime;

GRANT USAGE, SELECT
ON ALL SEQUENCES IN SCHEMA public
TO gestion_app_runtime;
```

Después crear el usuario `gestion_app` y asignarle el rol:

```bash
gcloud sql users create gestion_app \
  --instance=INSTANCE_NAME \
  --password="GENERAR_Y_GUARDAR_EN_UN_GESTOR_DE_SECRETOS" \
  --database-roles=gestion_app_runtime
```

Cloud SQL permite asignar roles de base de datos personalizados al crear el usuario. Los usuarios PostgreSQL creados con autenticación integrada reciben `cloudsqlsuperuser` salvo que se utilicen roles de base personalizados; para la API conviene utilizar el rol personalizado. Fuente oficial: https://cloud.google.com/sql/docs/postgres/create-manage-users

## 7. Conceder acceso IAM al Auth Proxy

La identidad que ejecuta el proxy necesita:

```text
roles/cloudsql.client
```

Para desarrollo local se puede usar la cuenta de Google autenticada con `gcloud`; para producción se recomienda una cuenta de servicio con permisos mínimos. Fuente oficial: https://cloud.google.com/sql/docs/postgres/connect-auth-proxy

## 8. Autenticar la máquina local

```bash
gcloud auth login
gcloud auth application-default login
```

El segundo comando permite que el Cloud SQL Auth Proxy use las credenciales ADC del usuario para desarrollo local.

## 9. Obtener el nombre de conexión

```bash
gcloud sql instances describe INSTANCE_NAME \
  --format='value(connectionName)'
```

Resultado esperado:

```text
PROJECT_ID:REGION:INSTANCE_NAME
```

## 10. Instalar Cloud SQL Auth Proxy

Descargar el binario correspondiente a Windows/Linux/macOS desde la documentación oficial: https://cloud.google.com/sql/docs/postgres/connect-auth-proxy

En Windows, por ejemplo:

```powershell
cloud-sql-proxy.exe --port 5432 PROJECT_ID:REGION:INSTANCE_NAME
```

El proxy escucha por defecto en localhost. No enlazarlo a `0.0.0.0` en el equipo de desarrollo.

Google advierte que exponer la interfaz del proxy permite que quien tenga acceso a ella intente conectarse a la instancia. Fuente: documentación oficial del Auth Proxy.

## 11. Configurar `DATABASE_URL`

Con el proxy ejecutándose:

```dotenv
DATABASE_URL=postgresql://gestion_app:TU_PASSWORD@127.0.0.1:5432/gestion_inteligente
DB_MIN_SIZE=1
DB_MAX_SIZE=5
DB_TIMEOUT_SECONDS=5
```

El backend solo ve `127.0.0.1:5432`; el proxy realiza la conexión segura a Cloud SQL.

## 12. Aplicar migraciones

Las migraciones crean extensiones, tablas, índices y contratos de procesamiento. La secuencia actual es:

```text
001_initial.sql
      ↓
002_embedding_claims.sql
      ↓
003_provenance_and_audit.sql
      ↓
004_runtime_hardening.sql
```

Desde `backend/`:

```bash
python scripts/migrate.py
```

Después:

```bash
python scripts/check_db.py
```

**Importante:** para el primer bootstrap, ejecutá `migrate.py` con una identidad con permisos de administrador de Cloud SQL. Las extensiones de Cloud SQL solo pueden ser creadas por usuarios con `cloudsqlsuperuser`. Una vez terminado el bootstrap, la API debe conectarse como `gestion_app`, no como `postgres`. Fuente oficial: https://cloud.google.com/sql/docs/postgres/extensions

Si `gestion_app` se usa para las siguientes migraciones, las migraciones deberán dejar de crear/modificar extensiones y el rol deberá tener los permisos DDL explícitos que se hayan decidido. Para este MVP mantenemos la separación simple: **admin para migraciones, runtime para la API**.

## 13. Verificar extensiones manualmente

```sql
SELECT extname, extversion
FROM pg_extension
WHERE extname IN ('postgis','vector','pg_trgm','pgcrypto','unaccent')
ORDER BY extname;
```

Para PostgreSQL 17, Cloud SQL documenta PostGIS 3.5.2 y pgvector 0.8.5 como versiones soportadas en el servicio; la versión exacta instalada debe comprobarse en la instancia. Fuente oficial: https://cloud.google.com/sql/docs/postgres/extensions

## 14. Protección de datos

Para esta fase:

- Backups automáticos: ON.
- PITR: ON.
- Retención de logs/WAL: según la edición y política del entorno; en Enterprise la documentación permite 1–7 días, y en Enterprise Plus 1–35 días.
- Probar una restauración antes de considerar el backup “confiable”.

Fuentes: https://cloud.google.com/sql/docs/postgres/backup-recovery/configure-pitr

## 15. Qué NO configurar todavía

No activar `log_statement=all` solo para “ver qué hace la aplicación”: Cloud SQL advierte que ese ajuste puede registrar contraseñas y recomienda mecanismos de auditoría específicos como pgAudit cuando realmente se necesita auditoría. Fuente oficial: https://cloud.google.com/sql/docs/postgres/flags

Tampoco hace falta introducir en esta fase:

- réplicas de lectura;
- Redis;
- particionado;
- múltiples instancias;
- un proxy pool adicional;
- un sistema de colas;
- una segunda base vectorial.

Primero medir con PostgreSQL + PostGIS + pgvector.

## 16. Orden completo del bootstrap

```text
Google Cloud project
      ↓
Cloud SQL Admin API
      ↓
PostgreSQL 17 instance
      ↓
database gestion_inteligente
      ↓
admin postgres
      ↓
role gestion_app_runtime
      ↓
user gestion_app
      ↓
Cloud SQL Client IAM
      ↓
Cloud SQL Auth Proxy
      ↓
DATABASE_URL localhost:5432
      ↓
001_initial.sql
      ↓
002_embedding_claims.sql
      ↓
003_provenance_and_audit.sql
      ↓
004_runtime_hardening.sql
      ↓
check_db.py
      ↓
FastAPI
```

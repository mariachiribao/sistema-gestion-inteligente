# BACKEND — Sistema de Gestión Inteligente

## Trabajo del área

El área **Backend** será responsable del desarrollo de los servicios y lógica necesaria para el funcionamiento del Sistema de Gestión Inteligente.

El trabajo inicial incluye:

* Diseñar e implementar los servicios necesarios para el MVP.
* Procesar las solicitudes realizadas desde el frontend.
* Gestionar la información utilizada por el sistema.
* Implementar las integraciones necesarias con las fuentes de información definidas.
* Proporcionar los servicios que necesite el Frontend.
* Participar en la integración del flujo completo del MVP.

La arquitectura y las tecnologías definitivas del Backend se irán definiendo durante el desarrollo del proyecto.

---

## Trabajo con GitHub desde VS Code

Cada integrante debe trabajar en su **rama**, evitando realizar cambios directamente sobre `main`.

### 1. Actualizar el proyecto

Abrir el proyecto en VS Code y abrir:

**Terminal → New Terminal**

```bash
git checkout main
git pull origin main
```

### 2. Ir a la rama de Backend

```bash
git checkout backend
```

Si la rama todavía no existe:

```bash
git checkout -b backend
git push -u origin backend
```

### 3. Realizar el trabajo

Modificar o agregar los archivos correspondientes al área Backend.

### 4. Revisar los cambios

```bash
git status
```

### 5. Guardar los cambios

```bash
git add .
git commit -m "Descripción breve del cambio"
```

Ejemplo:

```bash
git commit -m "Agrega servicio inicial del MVP"
```

### 6. Subir los cambios

```bash
git push origin backend
```

### 7. Crear Pull Request

Desde GitHub:

**Pull requests → New pull request**

Seleccionar:

```text
base: main
compare: backend
```

Agregar una breve descripción de los cambios y crear el Pull Request.

### 8. Integración

El cambio será revisado por el equipo y, una vez aprobado, se integrará a `main`.

**No realizar Push directamente sobre `main`.**



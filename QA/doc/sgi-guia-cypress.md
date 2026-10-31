# GUÍA DE AUTOMATIZACIÓN QA CON CYPRESS — SGI

Esta suite de pruebas automatizadas está contenida íntegramente dentro de la carpeta `QA/` para mantener independencia total respecto al código de `FRONTEND/` y `BACKEND/`.

---

## 1. Estructura de la Suite en `/QA`

```text
QA/
├── cypress/
│   ├── e2e/
│   │   ├── ui/
│   │   │   ├── 01_camino_feliz.cy.js              # Casos positivos CP-POS-01 a CP-POS-05
│   │   │   └── 02_validaciones_y_negativos.cy.js  # Casos negativos CP-NEG-01, CP-NEG-04 y detección BUG-01/03
│   │   └── api/
│   │       └── 03_contrato_territorio_api.cy.js   # Pruebas directas sobre POST /api/v1/territory
│   ├── fixtures/
│   │   └── caso_piloto.json                       # Datos de prueba del caso piloto y escenarios negativos
│   └── support/
│       ├── commands.js                            # Comandos reutilizables (cy.ingresarConsulta, etc.)
│       └── e2e.js                                 # Configuración global de soporte
├── doc/
│   ├── sgi-analisis-funcional.md
│   ├── sgi-matriz-casos-prueba.md
│   ├── sgi-reportes-ejecucion.md
│   └── sgi-guia-cypress.md
├── .gitignore
├── cypress.config.js
└── package.json
```

---

## 2. Instalación (una sola vez)

Abrir una terminal en VS Code y ubicarse en la carpeta `QA`:

```powershell
cd D:\2026\sistema-gestion-inteligente\QA
npm install
```

---

## 3. Cómo ejecutar las pruebas

### A. Para correr las pruebas de Interfaz (UI End-to-End)
1. En una **Terminal 1**, levantar el Frontend (si aún no está corriendo):
   ```powershell
   cd D:\2026\sistema-gestion-inteligente\FRONTEND\app
   npm run dev
   ```
2. En una **Terminal 2**, dentro de `QA/`:
   * **Modo visual interactivo (interfaz gráfica de Cypress):**
     ```powershell
     cd D:\2026\sistema-gestion-inteligente\QA
     npm run cy:open
     ```
   * **Modo consola (genera videos y capturas automáticamente en `QA/cypress/`):**
     ```powershell
     cd D:\2026\sistema-gestion-inteligente\QA
     npm run cy:run:ui
     ```

### B. Para correr las pruebas de API (Backend)
Con el servidor FastAPI corriendo en `http://127.0.0.1:8000`:
```powershell
cd D:\2026\sistema-gestion-inteligente\QA
npm run cy:run:api
```
*(Si el Backend está desplegado en Render u otra URL, se puede indicar con `$env:CYPRESS_API_URL="https://tu-url.onrender.com/api/v1"; npm run cy:run:api`).*

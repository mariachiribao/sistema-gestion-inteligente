import "./commands";

// Evitar que errores menores de recursos externos de terceros (como tiles de mapas en modo offline)
// detengan la ejecución de las pruebas funcionales de la aplicación.
Cypress.on("uncaught:exception", (err) => {
  if (err.message && err.message.includes("ResizeObserver")) {
    return false;
  }
  return true;
});

/// <reference types="cypress" />

describe("SGI — A. Casos Positivos / Camino Feliz (UI End-to-End)", () => {
  beforeEach(() => {
    cy.fixture("caso_piloto").as("datos");
    cy.visit("/");
  });

  it("CP-POS-02: Completar consulta usando el botón rápido 'Ver un ejemplo'", function () {
    cy.contains("h1", "ARGENTINA EMPRENDE").should("be.visible");
    cy.contains("h2", "¿Qué querés hacer y dónde?").should("be.visible");

    // Al inicio el botón Consultar debe estar deshabilitado con el textarea vacío
    cy.contains("button", "Consultar").should("be.disabled");

    // Hacer clic en 'Ver un ejemplo'
    cy.contains("button", "Ver un ejemplo").should("be.visible").click();

    // Verificar que el textarea se completó con el texto del caso piloto y se habilitó Consultar
    cy.get("textarea").should("have.value", this.datos.casoPiloto.consultaEjemploUI);
    cy.contains("button", "Consultar").should("not.be.disabled");
  });

  it("CP-POS-03: Mostrar el modal de confirmación y permitir Editar antes de confirmar", function () {
    cy.ingresarConsulta(this.datos.casoPiloto.consultaNatural);

    // Verificar apertura del Popup de confirmación con Actividad y Ubicación
    cy.contains("h2", "Confirmá tu consulta").should("be.visible");
    cy.contains("dt", "Actividad").next("dd").should("contain.text", this.datos.casoPiloto.actividadEsperada);
    cy.contains("dt", "Ubicación").next("dd").should("contain.text", this.datos.casoPiloto.direccionEsperada);

    // Probar botón Editar: cierra el modal y conserva el texto en el formulario
    cy.contains("button", "Editar").click();
    cy.contains("h2", "Confirmá tu consulta").should("not.exist");
    cy.get("textarea").should("have.value", this.datos.casoPiloto.consultaNatural);
  });

  it("CP-POS-01, CP-POS-04 y CP-POS-05: Camino feliz completo, Resumen de caso, Detalle territorial y Mapa", function () {
    cy.ingresarConsulta(this.datos.casoPiloto.consultaNatural);
    cy.confirmarPopupConsulta();

    // 1. Verificar cambio a vista MainStarted y bloque 'Resumen de tu caso'
    cy.contains("h1", "Resumen de tu caso").should("be.visible");
    cy.contains("TRÁMITE").should("be.visible");
    cy.contains("REQUISITOS").should("be.visible");
    cy.contains("DOCUMENTACIÓN").should("be.visible");
    cy.contains("RECORRIDO").should("be.visible");

    // 2. Verificar tarjeta de Resumen de ubicación (CP-POS-04)
    cy.get('section[aria-label="Resumen de ubicación"]').within(() => {
      cy.contains("Ubicación").should("be.visible");
      cy.contains("h2", "La actividad es compatible con esta ubicación").should("be.visible");
      cy.contains(`Plancheta ${this.datos.casoPiloto.planchetaEsperada}`).should("be.visible");
      cy.contains(this.datos.casoPiloto.mixturaEsperada).should("be.visible");
      cy.contains(`Rubro ${this.datos.casoPiloto.rubroCodigoEsperado}`).should("be.visible");

      // Abrir el desplegable 'Ver detalle territorial'
      cy.contains("button", "Ver detalle territorial")
        .should("have.attr", "aria-expanded", "false")
        .click()
        .should("have.attr", "aria-expanded", "true");

      // Verificar contenido desplegado y link oficial a Ciudad 3D
      cy.contains("Mixtura del suelo").should("be.visible");
      cy.contains("a", "Consultar en Ciudad 3D")
        .should("be.visible")
        .and("have.attr", "href", "https://ciudad3d.buenosaires.gob.ar/")
        .and("have.attr", "target", "_blank");
    });

    // 3. Verificar presencia del mapa interactivo MapLibre en la vista activa (CP-POS-05)
    cy.get(".maplibregl-map, canvas.maplibregl-canvas").should("exist");
  });
});

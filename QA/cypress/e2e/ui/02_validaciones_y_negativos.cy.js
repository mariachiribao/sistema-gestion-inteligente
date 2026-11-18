/// <reference types="cypress" />

describe("SGI — B/C. Validaciones de Formulario, Casos Negativos y Detección de Brechas (UI)", () => {
  beforeEach(() => {
    cy.fixture("caso_piloto").as("datos");
    cy.visit("/");
  });

  it("CP-NEG-01: Impedir el envío de una consulta vacía o compuesta solo por espacios", () => {
    cy.contains("button", "Consultar").should("be.disabled");

    // Escribir únicamente espacios en blanco
    cy.get("textarea").type("     ");
    cy.contains("button", "Consultar").should("be.disabled");
  });

  it("CP-NEG-04: Mostrar alerta de error visual cuando falla la consulta al servidor", function () {
    cy.ingresarConsulta(this.datos.casosNegativos.consultaConErrorSimulado);

    // Debe mostrarse el banner de error y no abrirse el popup de confirmación
    cy.contains("Error simulado: no se pudo obtener respuesta del servidor.").should("be.visible");
    cy.contains("h2", "Confirmá tu consulta").should("not.exist");

    // Al volver a escribir, el error debe limpiarse automáticamente
    cy.get("textarea").type(" nuevo intento");
    cy.contains("Error simulado: no se pudo obtener respuesta del servidor.").should("not.exist");
  });

  it("Validación UI: Permitir cerrar el aviso informativo de orientación oficial", () => {
    cy.contains("La orientación se construye con información oficial.").should("be.visible");
    cy.get('button[aria-label="Cerrar aviso"]').click();
    cy.contains("La orientación se construye con información oficial.").should("not.exist");
  });

  it("CP-DIR-01 (Detección BUG-01 / BUG-03): Rechazar una dirección inexistente en lugar de mostrar Corrientes 2500", function () {
    // NOTA QA: Este test valida la integración real. Mientras Consultar.ts use el fixture fijo,
    // este test fallará evidenciando BUG-01 y BUG-03 del reporte de ejecución.
    cy.ingresarConsulta(`Quiero abrir una cafetería en ${this.datos.casosDirecciones.direccionInexistente}`);

    // Cuando esté conectado al Backend real, no debería mostrar 'Av. Corrientes 2500, CABA'
    cy.contains("dd", "Av. Corrientes 2500, CABA").should("not.exist");
  });
});

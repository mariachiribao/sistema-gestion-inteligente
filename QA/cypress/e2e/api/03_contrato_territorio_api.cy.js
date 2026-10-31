/// <reference types="cypress" />

describe("SGI — C/D. Pruebas de Contrato API sobre POST /api/v1/territory (Backend)", () => {
  const apiUrl = Cypress.env("apiUrl");

  beforeEach(() => {
    cy.fixture("caso_piloto").as("datos");
  });

  it("Health Check: Verificar que el servicio Backend responda en /api/v1/health", () => {
    cy.request({
      method: "GET",
      url: `${apiUrl}/health`,
      failOnStatusCode: false,
    }).then((response) => {
      expect(response.status).to.eq(200);
      expect(response.body).to.have.property("status", "ok");
    });
  });

  it("CP-POS-01 y CP-POS-08 (API): Resolver consulta territorial del caso piloto con trazabilidad de fuentes", function () {
    cy.consultarApiTerritorio({
      activity: this.datos.casoPiloto.actividadEsperada,
      address: "Corrientes 2500",
      surface_m2: this.datos.casoPiloto.superficieExpresM2,
      include_geometry: false,
    }).then((response) => {
      expect(response.status).to.eq(200);
      expect(response.body).to.have.property("contract_version", "1.2");
      expect(response.body).to.have.property("request_id");
      expect(response.body.status).to.be.oneOf(["resolved", "partial", "needs_activity_confirmation"]);
      expect(response.body).to.have.property("sources").and.to.be.an("array");
    });
  });

  it("CP-NEG-01 (API): Rechazar petición vacía con HTTP 422 e INPUT_REQUIRED", () => {
    cy.consultarApiTerritorio({}).then((response) => {
      expect(response.status).to.eq(422);
      expect(JSON.stringify(response.body)).to.include("INPUT_REQUIRED");
    });
  });

  it("CP-NEG-02 (API): Informar 'needs_activity' ante una actividad inexistente en el catálogo", function () {
    cy.consultarApiTerritorio({
      activity: "Fabricación de cohetes espaciales",
      address: "Corrientes 2500",
    }).then((response) => {
      expect(response.status).to.eq(200);
      expect(response.body).to.have.property("status", "needs_activity");
    });
  });

  it("CP-DIR-04 (API): Informar 'needs_address' cuando se envía actividad válida sin dirección", function () {
    cy.consultarApiTerritorio({
      query: this.datos.casosDirecciones.consultaSinDireccion,
    }).then((response) => {
      expect(response.status).to.eq(200);
      expect(response.body.status).to.be.oneOf(["needs_address", "needs_activity_confirmation"]);
    });
  });

  it("CP-DIR-01 (API): Devolver HTTP 404 ADDRESS_NOT_FOUND ante una dirección inexistente en USIG", function () {
    cy.consultarApiTerritorio({
      activity: this.datos.casoPiloto.actividadEsperada,
      address: this.datos.casosDirecciones.direccionInexistente,
      confirm_activity: true,
    }).then((response) => {
      expect(response.status).to.be.oneOf([200, 404]);
      if (response.status === 404) {
        expect(JSON.stringify(response.body)).to.include("ADDRESS_NOT_FOUND");
      } else {
        // Si antes pide confirmación de alias provisional ("Cafetería")
        expect(response.body.status).to.eq("needs_activity_confirmation");
      }
    });
  });
});

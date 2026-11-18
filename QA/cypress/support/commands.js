/**
 * Comandos personalizados de Cypress para QA — Sistema de Gestión Inteligente
 */

Cypress.Commands.add("ingresarConsulta", (texto) => {
  cy.get("textarea")
    .should("be.visible")
    .clear()
    .type(texto);
  cy.contains("button", "Consultar")
    .should("not.be.disabled")
    .click();
});

Cypress.Commands.add("confirmarPopupConsulta", () => {
  cy.contains("h2", "Confirmá tu consulta").should("be.visible");
  cy.contains("button", "Confirmar").should("be.visible").click();
});

Cypress.Commands.add("consultarApiTerritorio", (payload) => {
  const apiUrl = Cypress.env("apiUrl");
  return cy.request({
    method: "POST",
    url: `${apiUrl}/territory`,
    body: payload,
    failOnStatusCode: false,
  });
});

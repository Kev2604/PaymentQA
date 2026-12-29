import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test.beforeEach(async ({ page }) => {
  await page.goto("/");
});

async function login(page: import("@playwright/test").Page): Promise<void> {
  await page.getByLabel("Usuario").fill("qa.user");
  await page.getByLabel("Contraseña").fill("Demo123!");
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page.getByRole("heading", { name: "Préstamos" })).toBeVisible();
}

test("login opens the Bancolab loans page", async ({ page }) => {
  await login(page);
  await expect(page.locator("#breadcrumbTitle")).toHaveText("Préstamos");
  await expect(page.getByText("Préstamo personal")).toBeVisible();
  await expect(page.getByRole("button", { name: "Simular préstamo" })).toBeVisible();
});

test("loan simulator calculates monthly payment", async ({ page }) => {
  await login(page);
  await page.getByRole("button", { name: "Simular préstamo" }).click();
  await expect(page.getByRole("heading", { name: "Simular préstamo" })).toBeVisible();
  await page.getByLabel("Monto solicitado").fill("15000");
  await page.getByLabel("Plazo").selectOption("36");
  await page.getByLabel("Propósito").fill("Reparaciones");
  await page.getByRole("button", { name: "Calcular" }).click();

  await expect(page.getByText("Cuota mensual estimada")).toBeVisible();
  await expect(page.locator("#loanTerm")).toHaveText("36 meses");
});

test("invalid credentials are rejected accessibly", async ({ page }) => {
  await page.getByLabel("Usuario").fill("qa.user");
  await page.getByLabel("Contraseña").fill("wrong");
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page.getByRole("alert")).toContainText("Usuario o contraseña inválidos");
  await expect(page.getByRole("heading", { name: "Préstamos" })).not.toBeVisible();
});

test("sidebar navigation opens a module", async ({ page }) => {
  await login(page);
  await page.getByRole("button", { name: "Cuentas" }).click();
  await expect(page.locator("#pageTitle")).toHaveText("Cuentas");
  await expect(page.getByText("Consulta las cuentas y saldos simulados")).toBeVisible();
});

test("logout returns to login", async ({ page }) => {
  await login(page);
  if (await page.locator("#logoutButton").isVisible()) {
    await page.locator("#logoutButton").click();
  } else {
    await page.locator("#topLogoutButton").click();
  }
  await expect(page.getByRole("heading", { name: "Accede a tu banca demo" })).toBeVisible();
});

test("login screen passes automated accessibility checks", async ({ page }) => {
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations).toEqual([]);
});

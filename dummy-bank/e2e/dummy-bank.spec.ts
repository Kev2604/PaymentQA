import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test.beforeEach(async ({ page }) => {
  await page.goto("/");
});

test("login and transfer flow", async ({ page }) => {
  await expect(page.getByRole("heading", { name: "Bienvenido a Quantum Bank" })).toBeVisible();
  await page.getByLabel("Usuario").fill("qa.user");
  await page.getByLabel("Contraseña").fill("Demo123!");
  await page.getByRole("button", { name: "Entrar" }).click();

  await expect(page.getByText("Hola, Alex QA")).toBeVisible();
  await page.getByLabel("Cuenta de destino").selectOption("QA-1002");
  await page.getByLabel("Monto").fill("1.25");
  await page.getByLabel("Nota").fill("Prueba E2E");
  await page.getByRole("button", { name: "Confirmar transferencia" }).click();

  await expect(page.getByText("Transferencia completada")).toBeVisible();
  await expect(page.getByText(/Prueba E2E/).first()).toBeVisible();
});

test("invalid credentials are rejected accessibly", async ({ page }) => {
  await page.getByLabel("Usuario").fill("qa.user");
  await page.getByLabel("Contraseña").fill("wrong");
  await page.getByRole("button", { name: "Entrar" }).click();

  await expect(page.getByRole("alert")).toContainText("Usuario o contraseña inválidos");
  await expect(page.getByText("Hola, Alex QA")).not.toBeVisible();
});

test("insufficient funds is shown as an error", async ({ page }) => {
  await page.getByLabel("Usuario").fill("qa.user");
  await page.getByLabel("Contraseña").fill("Demo123!");
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page.getByText("Hola, Alex QA")).toBeVisible();
  await page.getByLabel("Cuenta de destino").selectOption("QA-1002");
  await page.getByLabel("Monto").fill("999999");
  await page.getByRole("button", { name: "Confirmar transferencia" }).click();
  await expect(page.getByRole("status")).toContainText(/Fondos insuficientes|El monto no es válido/i);
});

test("logout returns to login", async ({ page }) => {
  await page.getByLabel("Usuario").fill("qa.user");
  await page.getByLabel("Contraseña").fill("Demo123!");
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page.getByText("Hola, Alex QA")).toBeVisible();
  await page.getByRole("button", { name: "Cerrar sesión" }).click();
  await expect(page.getByRole("heading", { name: "Bienvenido a Quantum Bank" })).toBeVisible();
});

test("login screen passes automated accessibility checks", async ({ page }) => {
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations).toEqual([]);
});

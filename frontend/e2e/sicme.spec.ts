import { test, expect } from "@playwright/test";
import { adultPatient, bookViaApi, loginAsAdmin, nextSlot } from "./helpers";

test("una cita de la web se copia, se marca como pasada a SICME y vuelve a avisar si se cancela", async ({ page, request, context }) => {
    await context.grantPermissions(["clipboard-read", "clipboard-write"]);
    const patient = adultPatient("Paciente E2E Sicme");
    expect((await bookViaApi(request, await nextSlot(request), patient)).status()).toBe(201);

    await loginAsAdmin(page);
    await page.getByRole("navigation", { name: "Secciones del panel" }).getByRole("link", { name: "Citas" }).click();
    await page.getByRole("checkbox", { name: /pendientes de pasar a SICME/ }).check();

    const row = page.getByRole("row").filter({ hasText: patient.name });
    await row.getByRole("button", { name: /Falta en SICME/ }).click();
    const form = page.getByRole("region", { name: `Registrar en SICME la cita de ${patient.name}` });

    // «Atrás» cierra la ficha y deja en Citas, con el filtro puesto; no sale de la página
    await page.goBack();
    await expect(form).toHaveCount(0);
    await expect(page).toHaveURL(/\/appointments$/);
    await expect(page.getByRole("checkbox", { name: /pendientes de pasar a SICME/ })).toBeChecked();
    await row.getByRole("button", { name: /Falta en SICME/ }).click();

    await form.getByRole("button", { name: "Copiar núm. documento" }).click();
    await expect(form.getByText("Copiado")).toBeVisible();
    expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(patient.document);

    await form.getByRole("button", { name: "Ya la registré en SICME" }).click();
    await expect(page.getByRole("status").filter({ hasText: "SICME quedó al día" })).toBeVisible();
    await expect(row).toHaveCount(0);
    await expect(page).toHaveURL(/\/appointments$/);

    await page.getByRole("checkbox", { name: /pendientes de pasar a SICME/ }).uncheck();
    await expect(row.getByRole("button", { name: /Deshacer/ })).toBeVisible();

    // Lo mismo al reprogramar
    await row.getByRole("button", { name: /Reprogramar/ }).click();
    const move = page.getByRole("region", { name: /Reprogramar la cita/ });
    await expect(move).toBeVisible();
    await page.goBack();
    await expect(move).toHaveCount(0);
    await expect(page).toHaveURL(/\/appointments$/);

    await row.getByRole("combobox").selectOption("cancelada");
    await row.getByRole("button", { name: /Cancelar en SICME/ }).click();
    await page.getByRole("button", { name: "Ya la cancelé en SICME" }).click();
    await expect(row.getByRole("button", { name: /SICME/ })).toHaveCount(0);
});

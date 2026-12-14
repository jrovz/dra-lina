import { test, expect } from "@playwright/test";

test.describe("Navegación en el celular @movil", () => {
    test("el menú se abre, se cierra con Escape y lleva a la reserva", async ({ page }) => {
        await page.goto("/");
        const toggle = page.getByRole("button", { name: "Abrir menú" });
        await expect(toggle).toHaveAttribute("aria-expanded", "false");

        await toggle.click();
        const close = page.getByRole("button", { name: "Cerrar menú" });
        await expect(close).toHaveAttribute("aria-expanded", "true");
        await expect(page.locator("#menu-movil")).toBeVisible();

        await page.keyboard.press("Escape");
        await expect(page.locator("#menu-movil")).toHaveCount(0);
        await expect(page.getByRole("button", { name: "Abrir menú" })).toHaveAttribute("aria-expanded", "false");

        await page.getByRole("button", { name: "Abrir menú" }).click();
        await page.locator("#menu-movil").getByRole("link", { name: "Agendar cita" }).click();
        await expect(page).toHaveURL(/\/reservar$/);
        await expect(page.getByRole("heading", { name: "¿Qué servicio necesitas?" })).toBeVisible();
        // Al navegar, el menú se cierra solo
        await expect(page.locator("#menu-movil")).toHaveCount(0);
    });
});

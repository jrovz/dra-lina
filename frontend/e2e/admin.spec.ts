import { test, expect, type Page } from "@playwright/test";
import { ADMIN, adultPatient, bookViaApi, nextSlot } from "./helpers";

// El login permite 5 intentos por minuto: estas pruebas hacen solo los necesarios.

async function login(page: Page, user: string, password: string) {
    await page.goto("/login");
    await page.getByLabel("Usuario").fill(user);
    await page.getByLabel("Contraseña").fill(password);
    await page.getByRole("button", { name: "Iniciar sesión" }).click();
}

test.describe("Panel de administración", () => {
    test("sin sesión, el panel redirige al login", async ({ page }) => {
        await page.goto("/dashboard");
        await expect(page).toHaveURL(/\/login$/);
        await expect(page.getByRole("heading", { name: "Panel de la Dra. Lina" })).toBeVisible();
    });

    test("con credenciales incorrectas se muestra un error y no se entra", async ({ page }) => {
        await login(page, ADMIN.user, "contraseña-incorrecta");
        // (Next añade su propio role="alert" para anunciar rutas: se filtra por texto)
        await expect(page.getByRole("alert").filter({ hasText: "Usuario o contraseña incorrectos." })).toBeVisible();
        await expect(page).toHaveURL(/\/login$/);
        // Las credenciales ligadas al error se anuncian a los lectores de pantalla
        await expect(page.getByLabel("Contraseña")).toHaveAttribute("aria-describedby", "error-login");
    });

    test("el administrador entra, recarga sin perder la sesión, ve las citas y sale", async ({ page, request }) => {
        // Una cita nueva para comprobar que aparece en el listado
        const patient = adultPatient("Paciente E2E Panel");
        const booking = await bookViaApi(request, await nextSlot(request), patient);
        expect(booking.status()).toBe(201);

        await login(page, ADMIN.user, ADMIN.password);
        await expect(page).toHaveURL(/\/dashboard$/);
        await expect(page.getByRole("heading", { name: "Resumen" })).toBeVisible();

        // Regresión: antes, recargar el panel expulsaba al login
        await page.reload();
        await expect(page).toHaveURL(/\/dashboard$/);
        await expect(page.getByRole("heading", { name: "Resumen" })).toBeVisible();

        await page.getByRole("navigation", { name: "Secciones del panel" }).getByRole("link", { name: "Citas" }).click();
        await expect(page.getByRole("heading", { name: "Citas" })).toBeVisible();
        const row = page.getByRole("row").filter({ hasText: patient.name });
        await expect(row).toBeVisible();
        await expect(row.getByRole("combobox", { name: `Estado de la cita de ${patient.name}` })).toHaveValue("pendiente_confirmacion");

        // Editar un médico se refleja en la web sin volver a compilar
        await page.getByRole("navigation", { name: "Secciones del panel" }).getByRole("link", { name: "Médicos y horarios" }).click();
        const card = page.getByRole("listitem").filter({ has: page.getByRole("heading", { name: "Dr. Andrés Ejemplo" }) });
        for (const bio of ["Presentación editada E2E", "Control de niño sano, vacunación y consulta pediátrica general."]) {
            await card.getByRole("button", { name: "Editar datos" }).click();
            await expect(card.getByLabel("Nombre")).toHaveValue("Dr. Andrés Ejemplo");
            await card.getByLabel("Presentación").fill(bio);
            await card.getByRole("button", { name: "Guardar cambios" }).click();
            await expect(card.getByRole("button", { name: "Editar datos" })).toBeVisible();
            const web = await page.context().newPage();
            for (const path of ["/doctores", "/"]) {
                await web.goto(path);
                await expect(web.getByText(bio)).toBeVisible();
            }
            await web.close();
        }

        await page.getByRole("button", { name: "Cerrar sesión" }).click();
        await expect(page).toHaveURL(/\/login$/);

        // Tras cerrar sesión el panel vuelve a estar protegido
        await page.goto("/dashboard");
        await expect(page).toHaveURL(/\/login$/);
    });
});

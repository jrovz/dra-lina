import { test, expect, type Page } from "@playwright/test";
import { ADMIN, adultPatient, bookViaApi, displayTime, freeSlots, nextSlot } from "./helpers";

async function loginAsAdmin(page: Page) {
    await page.goto("/login");
    await page.getByLabel("Usuario").fill(ADMIN.user);
    await page.getByLabel("Contraseña").fill(ADMIN.password);
    await page.getByRole("button", { name: "Iniciar sesión" }).click();
    await expect(page).toHaveURL(/\/dashboard$/);
}

test("el panel añade una pausa, bloquea un día y mueve la cita que quedó en él", async ({ page, request }) => {
    const slot = await nextSlot(request);
    const patient = adultPatient("Paciente E2E Agenda");
    expect((await bookViaApi(request, slot, patient)).status()).toBe(201);
    await loginAsAdmin(page);
    const menu = page.getByRole("navigation", { name: "Secciones del panel" });

    // Una segunda franja en un día que ya atiende
    await menu.getByRole("link", { name: "Médicos y horarios" }).click();
    const card = page.getByRole("listitem").filter({ has: page.getByRole("heading", { name: slot.doctor_name }) });
    await card.getByRole("button", { name: "Editar horario" }).click();
    await card.getByRole("button", { name: "Añadir franja al Lunes" }).click();
    await card.getByLabel("Lunes, franja 2: inicio").fill("19:00");
    await card.getByLabel("Lunes, franja 2: fin").fill("18:30");
    await expect(card.getByText("La hora de fin debe ser posterior al inicio.")).toBeVisible();
    await card.getByLabel("Lunes, franja 2: fin").fill("20:00");
    await card.getByRole("button", { name: "Guardar horario" }).click();
    await expect(card.getByText("Horario guardado.")).toBeVisible();

    // Bloquear el día de la cita avisa de que queda una cita activa
    const blocks = page.getByRole("region", { name: "Días sin atención" });
    await blocks.getByLabel("Desde").fill(slot.date);
    await blocks.getByLabel("Quién no atiende").selectOption({ label: slot.doctor_name });
    await blocks.getByLabel("Motivo (opcional)").fill("Congreso");
    await blocks.getByRole("button", { name: "Bloquear días" }).click();
    await expect(blocks.getByText(`${slot.doctor_name} · Congreso`)).toBeVisible();
    await expect(blocks.getByText(/citas? activas? en esos días/)).toBeVisible();
    expect(await freeSlots(request, slot.doctor_id, slot.date, slot.service_id)).toEqual([]);

    // La web lo explica sin mostrar el motivo
    const target = await nextSlot(request);
    const web = await page.context().newPage();
    await web.goto(`/reservar?service=${slot.service_id}&doctor=${slot.doctor_id}&date=${slot.date}`);
    await expect(web.getByText("Ese día no hay atención. Prueba con otra fecha.")).toBeVisible();
    await web.close();

    // Mover la cita a la siguiente hora libre
    await menu.getByRole("link", { name: "Citas" }).click();
    await page.getByRole("button", { name: `Reprogramar la cita de ${patient.name}` }).click();
    const form = page.getByRole("region", { name: `Reprogramar la cita de ${patient.name}` });
    await form.getByLabel("Nuevo día").fill(slot.date);
    await expect(form.getByText("Día bloqueado: Congreso.")).toBeVisible();
    await form.getByLabel("Médico").selectOption({ label: target.doctor_name });
    await form.getByLabel("Nuevo día").fill(target.date);
    await form.locator("label").filter({ hasText: new RegExp(`^${displayTime(target.time)}$`) }).click();
    await form.getByRole("button", { name: "Mover la cita" }).click();
    await expect(page.getByRole("status").filter({ hasText: `Cita de ${patient.name} movida` })).toBeVisible();
    expect(await freeSlots(request, target.doctor_id, target.date, target.service_id)).not.toContain(target.time);

    // Se deja la agenda como estaba para las demás pruebas
    await menu.getByRole("link", { name: "Médicos y horarios" }).click();
    await blocks.getByRole("button", { name: /Desbloquear/ }).click();
    await expect(blocks.getByText("No hay días bloqueados.")).toBeVisible();
});

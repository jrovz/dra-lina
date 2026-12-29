import { test, expect, type Page } from "@playwright/test";
import { adultPatient, displayTime, freeSlots, loginAsAdmin, minorPatient, slotWithAlternative } from "./helpers";

async function openForm(page: Page) {
    await loginAsAdmin(page);
    await page.getByRole("navigation", { name: "Secciones del panel" }).getByRole("link", { name: "Citas" }).click();
    await page.getByRole("button", { name: "Nueva cita" }).click();
    return page.getByRole("region", { name: "Nueva cita" });
}

test("el consultorio registra una cita por teléfono y queda pendiente de pasar a SICME", async ({ page, request }) => {
    const slot = await slotWithAlternative(request);
    const minor = minorPatient();
    const form = await openForm(page);

    await form.getByLabel("Servicio").selectOption({ label: slot.service_name });
    await form.getByLabel("Médico", { exact: true }).selectOption(String(slot.doctor_id));
    await form.getByLabel("Día").fill(slot.date);
    await form.getByText(displayTime(slot.time), { exact: true }).click();
    await form.getByLabel("Nombre completo").fill(minor.name);
    await form.getByLabel("Número de documento").fill(minor.document);

    // El responsable legal aparece solo si la edad es de un menor
    await expect(form.getByRole("group", { name: "Responsable legal del menor" })).toHaveCount(0);
    await form.getByLabel("Edad en años").fill(String(minor.age));
    await form.getByLabel("Nombre del responsable").fill(minor.guardian.name);
    await form.getByLabel("Parentesco").selectOption("madre");
    await form.getByLabel("Documento del responsable").fill(minor.guardian.document);
    await form.getByLabel("Celular del responsable").fill(minor.guardian.phone);
    await form.getByRole("checkbox", { name: /lo acompañaré a la consulta/ }).check();
    await form.getByRole("checkbox", { name: /tratamiento de mis datos personales/ }).check();
    await form.getByRole("checkbox", { name: /tratamiento de datos de salud/ }).check();
    await form.getByRole("button", { name: "Guardar la cita" }).click();

    await expect(page.getByRole("status").filter({ hasText: "Falta pasarla a SICME" })).toBeVisible();
    await expect(form).toHaveCount(0);
    expect(await freeSlots(request, slot.doctor_id, slot.date, slot.service_id)).not.toContain(slot.time);

    await page.getByRole("checkbox", { name: /pendientes de pasar a SICME/ }).check();
    const row = page.getByRole("row").filter({ hasText: minor.document });
    await expect(row.getByRole("button", { name: /Falta en SICME/ })).toBeVisible();
    await expect(row.getByRole("combobox")).toHaveValue("confirmada");
    await row.getByRole("link", { name: minor.name }).click();
    await expect(page.getByText(/Por teléfono/)).toBeVisible();
});

test("una cita que ya estaba en SICME se copia sin autorización y ocupa su hora en la web", async ({ page, request }) => {
    const slot = await slotWithAlternative(request);
    const patient = adultPatient("Paciente E2E Desde Sicme");
    const form = await openForm(page);

    await form.getByText("Ya estaba en SICME").click();
    await expect(form.getByRole("group", { name: "Autorización de datos" })).toHaveCount(0);
    await form.getByLabel("Servicio").selectOption({ label: slot.service_name });
    await form.getByLabel("Médico", { exact: true }).selectOption(String(slot.doctor_id));
    await form.getByLabel("Día").fill(slot.date);
    await form.getByLabel("Hora en SICME").fill(slot.time);
    await form.getByLabel("Nombre completo").fill(patient.name);
    await form.getByLabel("Número de documento").fill(patient.document);
    await form.getByLabel("Edad en años").fill(String(patient.age));
    await form.getByRole("button", { name: "Guardar la cita" }).click();

    // Queda abierto para copiar la siguiente, con el día puesto y el paciente vacío
    await expect(form.getByRole("status")).toContainText("Puedes escribir la siguiente");
    await expect(form.getByLabel("Nombre completo")).toHaveValue("");
    await expect(form.getByLabel("Día")).toHaveValue(slot.date);
    expect(await freeSlots(request, slot.doctor_id, slot.date, slot.service_id)).not.toContain(slot.time);

    await form.getByRole("button", { name: "Cerrar" }).click();
    const row = page.getByRole("row").filter({ hasText: patient.document });
    await expect(row.getByRole("button", { name: /Deshacer/ })).toBeVisible();
});

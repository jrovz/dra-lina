import { test, expect } from "@playwright/test";
import {
    acceptRequiredConsents, adultPatient, bookViaApi, displayTime, freeSlots, minorPatient,
    nextSlot, serviceByName, slotWithAlternative,
} from "./helpers";

test.describe("Reserva de citas", () => {
    test("un adulto reserva paso a paso y la hora deja de estar libre", async ({ page, request }) => {
        const service = await serviceByName(request, "Consulta de medicina general");
        const slot = await nextSlot(request, service.id);
        const patient = adultPatient();

        await page.goto("/reservar");

        // Paso 1: servicio
        await expect(page.getByRole("heading", { name: "¿Qué servicio necesitas?" })).toBeVisible();
        await page.getByRole("radio", { name: new RegExp(service.name) }).check();
        await page.getByRole("button", { name: "Continuar" }).click();

        // Paso 2: médico (el foco pasa al título del paso)
        const doctorHeading = page.getByRole("heading", { name: "¿Con quién quieres la cita?" });
        await expect(doctorHeading).toBeFocused();
        await page.getByRole("radio", { name: new RegExp(slot.doctor_name) }).check();
        await page.getByRole("button", { name: "Continuar" }).click();

        // Paso 3: día y hora
        await expect(page.getByRole("heading", { name: "Elige el día y la hora" })).toBeVisible();
        await page.getByLabel("Día").fill(slot.date);
        // El radio de la hora está oculto visualmente: se pulsa su etiqueta, como haría una persona
        await page.locator("label").filter({ hasText: new RegExp(`^${displayTime(slot.time)}$`) }).click();
        await expect(page.getByRole("radio", { name: displayTime(slot.time), exact: true })).toBeChecked();
        await page.getByRole("button", { name: "Continuar" }).click();

        // Paso 4: datos y autorizaciones
        await expect(page.getByRole("heading", { name: "Tus datos" })).toBeVisible();
        await page.getByRole("radio", { name: /Para mí/ }).check();
        await page.getByLabel("Nombre completo", { exact: true }).fill(patient.name);
        await page.getByLabel("Número de documento", { exact: true }).fill(patient.document);
        await page.getByLabel("Celular", { exact: true }).fill(patient.phone);
        await page.getByLabel("Edad", { exact: true }).fill(String(patient.age));
        await acceptRequiredConsents(page);
        await page.getByRole("button", { name: "Revisar la cita" }).click();

        // Paso 5: resumen y confirmación
        await expect(page.getByRole("heading", { name: "Revisa y confirma" })).toBeFocused();
        const summary = page.locator("dl").first();
        await expect(summary).toContainText(service.name);
        await expect(summary).toContainText(slot.doctor_name);
        await expect(summary).toContainText(displayTime(slot.time));
        await expect(summary).toContainText(patient.name);
        await page.getByRole("button", { name: "Confirmar cita" }).click();

        await expect(page.getByRole("heading", { name: "Cita solicitada" })).toBeVisible();
        await expect(page.getByText(`confirme al ${patient.phone}`)).toBeVisible();

        // La agenda ya no ofrece esa hora a nadie más
        expect(await freeSlots(request, slot.doctor_id, slot.date, service.id)).not.toContain(slot.time);
    });

    test("desde la portada se reserva para un menor con su responsable legal", async ({ page, request }) => {
        const slot = await nextSlot(request);
        const child = minorPatient();

        await page.goto("/");
        const card = page.getByRole("region", { name: "Próxima hora disponible" });
        await expect(card).toContainText(displayTime(slot.time));
        await card.getByRole("link", { name: "Reservar esta hora" }).click();

        // El enlace lleva servicio, médico, día y hora: se salta directo a los datos
        await expect(page).toHaveURL(/\/reservar\?.*time=/);
        await expect(page.getByRole("heading", { name: "Tus datos" })).toBeVisible();

        await page.getByRole("radio", { name: /Para un menor de edad/ }).check();
        await expect(page.getByRole("heading", { name: "Responsable legal que lo acompaña" })).toBeVisible();

        await page.getByLabel("Nombre completo del menor").fill(child.name);
        await page.getByLabel("Documento del menor").fill(child.document);
        await page.getByLabel("Edad del menor").fill(String(child.age));

        await page.getByLabel("Nombre completo", { exact: true }).fill(child.guardian.name);
        await page.getByLabel("Número de documento", { exact: true }).fill(child.guardian.document);
        await page.getByLabel("Parentesco con el menor").selectOption("madre");
        await page.getByLabel("Celular", { exact: true }).fill(child.guardian.phone);
        await page.getByRole("checkbox", { name: /Declaro que soy el padre, la madre o el representante legal/ }).check();
        await acceptRequiredConsents(page);
        await page.getByRole("button", { name: "Revisar la cita" }).click();

        await expect(page.getByRole("heading", { name: "Revisa y confirma" })).toBeVisible();
        await expect(page.getByRole("heading", { name: "Responsable legal" })).toBeVisible();
        await expect(page.getByText(child.guardian.name)).toBeVisible();
        await page.getByRole("button", { name: "Confirmar cita" }).click();

        await expect(page.getByRole("heading", { name: "Cita solicitada" })).toBeVisible();
        // Con un menor, la confirmación va al celular del responsable
        await expect(page.getByText(`confirme al ${child.guardian.phone}`)).toBeVisible();
    });

    test("el formulario de datos explica cada error y lleva el foco al primero", async ({ page, request }) => {
        const slot = await nextSlot(request);
        await page.goto(`/reservar?service=${slot.service_id}&doctor=${slot.doctor_id}&date=${slot.date}&time=${slot.time}`);
        const review = page.getByRole("button", { name: "Revisar la cita" });

        // Sin elegir para quién es la cita
        await review.click();
        await expect(page.getByText("Elige para quién es la cita.")).toBeVisible();
        await expect(page.getByRole("radio", { name: /Para mí/ })).toBeFocused();

        // Campos vacíos y autorizaciones sin marcar
        await page.getByRole("radio", { name: /Para mí/ }).check();
        await review.click();
        const name = page.getByLabel("Nombre completo", { exact: true });
        await expect(name).toBeFocused();
        await expect(name).toHaveAttribute("aria-invalid", "true");
        await expect(page.getByText("Escribe el nombre completo del paciente.")).toBeVisible();
        await expect(page.getByText("Necesitamos esta autorización para agendar la cita.")).toBeVisible();

        // Una edad de menor con la opción «Para mí» se señala, sin cambiarla sola
        const patient = adultPatient();
        await name.fill(patient.name);
        await page.getByLabel("Número de documento", { exact: true }).fill(patient.document);
        await page.getByLabel("Celular", { exact: true }).fill(patient.phone);
        await page.getByLabel("Edad", { exact: true }).fill("15");
        await acceptRequiredConsents(page);
        await review.click();
        await expect(page.getByLabel("Edad", { exact: true })).toBeFocused();
        await expect(page.getByText(/Con 15 años el paciente es menor de edad. Cambia la opción/)).toBeVisible();
        await expect(page.getByRole("heading", { name: "Revisa y confirma" })).toHaveCount(0);
    });

    test("si otra persona toma la hora antes de confirmar, el error es claro", async ({ page, request }) => {
        const slot = await slotWithAlternative(request);
        const patient = adultPatient("Paciente E2E Tardío");

        await page.goto(`/reservar?service=${slot.service_id}&doctor=${slot.doctor_id}&date=${slot.date}&time=${slot.time}`);
        await page.getByRole("radio", { name: /Para mí/ }).check();
        await page.getByLabel("Nombre completo", { exact: true }).fill(patient.name);
        await page.getByLabel("Número de documento", { exact: true }).fill(patient.document);
        await page.getByLabel("Celular", { exact: true }).fill(patient.phone);
        await page.getByLabel("Edad", { exact: true }).fill(String(patient.age));
        await acceptRequiredConsents(page);
        await page.getByRole("button", { name: "Revisar la cita" }).click();
        await expect(page.getByRole("heading", { name: "Revisa y confirma" })).toBeVisible();

        // Mientras tanto, otra persona reserva esa misma hora
        const other = await bookViaApi(request, slot, adultPatient("Paciente E2E Rápido"));
        expect(other.status()).toBe(201);

        await page.getByRole("button", { name: "Confirmar cita" }).click();
        // (Next añade su propio role="alert" para anunciar rutas: se filtra por texto)
        await expect(page.getByRole("alert").filter({ hasText: /El horario seleccionado (ya )?no está disponible/ })).toBeVisible();
        await expect(page.getByRole("heading", { name: "Cita solicitada" })).toHaveCount(0);

        // Vuelve a la agenda actualizada, sin la hora ocupada, y conserva lo escrito
        await expect(page.getByRole("heading", { name: "Elige el día y la hora" })).toBeFocused();
        await expect(page.getByRole("radio", { name: displayTime(slot.time), exact: true })).toHaveCount(0);
        const [next] = await freeSlots(request, slot.doctor_id, slot.date, slot.service_id);
        await page.locator("label").filter({ hasText: new RegExp(`^${displayTime(next)}$`) }).click();
        await page.getByRole("button", { name: "Continuar" }).click();
        await expect(page.getByLabel("Nombre completo", { exact: true })).toHaveValue(patient.name);
    });
});

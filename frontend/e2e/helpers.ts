import { expect, type APIRequestContext, type Page } from "@playwright/test";

/** Backend aislado de los tests (ver playwright.config.ts). */
export const API_URL = process.env.E2E_API_URL!;

export const ADMIN = {
    user: process.env.E2E_ADMIN_USER!,
    password: process.env.E2E_ADMIN_PASSWORD!,
};

interface Service { id: number; name: string; duration_minutes: number }
export interface Slot { date: string; time: string; doctor_id: number; doctor_name: string; service_id: number; service_name: string }

export async function serviceByName(request: APIRequestContext, name: string): Promise<Service> {
    const res = await request.get(`${API_URL}/api/v1/services`);
    expect(res.ok()).toBeTruthy();
    const service = ((await res.json()).data as Service[]).find((s) => s.name === name);
    expect(service, `servicio "${name}" en el seed`).toBeTruthy();
    return service!;
}

/** Próxima franja libre real para un servicio (la misma que muestra la portada). */
export async function nextSlot(request: APIRequestContext, serviceId?: number): Promise<Slot> {
    const query = serviceId ? `?service_id=${serviceId}` : "";
    const res = await request.get(`${API_URL}/api/v1/next-slot${query}`);
    expect(res.ok()).toBeTruthy();
    const slot = (await res.json()).data as Slot | null;
    expect(slot, "el seed debe dejar horas libres en los próximos 30 días").toBeTruthy();
    return slot!;
}

export async function freeSlots(request: APIRequestContext, doctorId: number, date: string, serviceId: number): Promise<string[]> {
    const res = await request.get(`${API_URL}/api/v1/doctors/${doctorId}/slots?date=${date}&service_id=${serviceId}`);
    expect(res.ok()).toBeTruthy();
    return (await res.json()).data as string[];
}

const toMinutes = (hhmm: string) => {
    const [h, m] = hhmm.split(":").map(Number);
    return h * 60 + m;
};

/**
 * Hora libre en un día posterior al de la próxima franja, con otra hora libre después de ella.
 * La próxima franja puede ser la última del día, según la hora a la que se ejecuten las pruebas.
 */
export async function slotWithAlternative(request: APIRequestContext): Promise<Slot> {
    const slot = await nextSlot(request);
    const services = (await (await request.get(`${API_URL}/api/v1/services`)).json()).data as Service[];
    const duration = services.find((s) => s.id === slot.service_id)!.duration_minutes;
    const day = new Date(`${slot.date}T00:00:00Z`);
    for (let i = 0; i < 14; i++) {
        day.setUTCDate(day.getUTCDate() + 1);
        const date = day.toISOString().slice(0, 10);
        const free = await freeSlots(request, slot.doctor_id, date, slot.service_id);
        if (free.some((time) => toMinutes(time) >= toMinutes(free[0]) + duration)) {
            return { ...slot, date, time: free[0] };
        }
    }
    throw new Error("El seed debe dejar un día con dos horas libres en las próximas dos semanas");
}

/** Reserva directa por API (para preparar escenarios, no para probar la interfaz). */
export async function bookViaApi(request: APIRequestContext, slot: Slot, patient: ReturnType<typeof adultPatient>) {
    const consent = await request.get(`${API_URL}/api/v1/privacy/consent`);
    const policyVersion = (await consent.json()).data.policy_version as string;
    return request.post(`${API_URL}/api/v1/appointments`, {
        data: {
            name: patient.name, document_id: patient.document, phone: patient.phone, age: patient.age,
            service_id: slot.service_id, doctor_id: slot.doctor_id, date: slot.date, time: slot.time,
            is_minor: false,
            consent: { policy_version: policyVersion, general: true, sensitive: true, reminders: false },
        },
    });
}

/** Datos únicos por ejecución: el backend no sobrescribe pacientes existentes. */
function uniqueDigits() {
    return `${Date.now()}`.slice(-8) + `${Math.floor(Math.random() * 90 + 10)}`;
}

export function adultPatient(name = "Paciente E2E Adulto") {
    return { name, document: uniqueDigits(), phone: "3001234567", age: 34 };
}

export function minorPatient() {
    return {
        name: "Menor E2E", document: uniqueDigits(), age: 7,
        guardian: { name: "Responsable E2E", document: uniqueDigits(), phone: "3109876543" },
    };
}

/** Formato de hora del asistente: "08:30" -> "8:30 a. m." */
export function displayTime(hhmm: string) {
    const [h, m] = hhmm.split(":").map(Number);
    const hour12 = h % 12 === 0 ? 12 : h % 12;
    return `${hour12}:${String(m).padStart(2, "0")} ${h < 12 ? "a. m." : "p. m."}`;
}

/** Marca las dos autorizaciones obligatorias del paso "Tus datos". */
export async function acceptRequiredConsents(page: Page) {
    await page.getByRole("checkbox", { name: /tratamiento de mis datos personales/ }).check();
    await page.getByRole("checkbox", { name: /tratamiento de datos de salud/ }).check();
}

/**
 * Entra al panel. El login admite 5 intentos por minuto: solo la primera vez usa el formulario
 * y las siguientes reutilizan esa sesión (el login en sí se prueba en admin.spec.ts).
 */
export async function loginAsAdmin(page: Page) {
    await page.goto("/login");
    const saved = process.env.E2E_ADMIN_SESSION;
    if (saved) {
        await page.evaluate((session) => Object.assign(localStorage, JSON.parse(session)), saved);
        await page.goto("/dashboard");
    } else {
        await page.getByLabel("Usuario").fill(ADMIN.user);
        await page.getByLabel("Contraseña").fill(ADMIN.password);
        await page.getByRole("button", { name: "Iniciar sesión" }).click();
    }
    await expect(page).toHaveURL(/\/dashboard$/);
    await expect(page.getByRole("heading", { name: "Resumen" })).toBeVisible();
    process.env.E2E_ADMIN_SESSION = await page.evaluate(() => JSON.stringify({ ...localStorage }));
}

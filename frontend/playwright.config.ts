import { randomBytes } from "node:crypto";
import { defineConfig, devices } from "@playwright/test";

/*
 * Tests end-to-end: levantan un backend aislado (SQLite nueva + seed) y una
 * compilación de producción del frontend en puertos propios, sin tocar los
 * servidores de desarrollo (5000 y 3000) ni la base de datos de desarrollo.
 *
 *   npx playwright test           # ejecuta todo
 *   npx playwright test --ui      # modo interactivo
 */

const API_PORT = process.env.E2E_API_PORT ?? "5002";
const WEB_PORT = process.env.E2E_WEB_PORT ?? "3200";

// Credenciales del administrador de prueba: se generan en cada ejecución y solo
// viajan por variables de entorno (los workers las heredan del proceso principal).
process.env.E2E_ADMIN_USER ??= "admin_e2e";
process.env.E2E_ADMIN_PASSWORD ??= randomBytes(18).toString("base64url");
process.env.E2E_API_URL = `http://localhost:${API_PORT}`;

export default defineConfig({
    testDir: "./e2e",
    // Las pruebas comparten base de datos y agenda: una a la vez
    fullyParallel: false,
    workers: 1,
    forbidOnly: !!process.env.CI,
    retries: process.env.CI ? 1 : 0,
    reporter: [["list"], ["html", { open: "never" }]],
    timeout: 30_000,
    expect: { timeout: 10_000 },
    use: {
        baseURL: `http://localhost:${WEB_PORT}`,
        locale: "es-CO",
        timezoneId: "America/Bogota",
        trace: "retain-on-failure",
        screenshot: "only-on-failure",
    },
    projects: [
        { name: "escritorio", use: { ...devices["Desktop Chrome"] }, grepInvert: /@movil/ },
        { name: "movil", use: { ...devices["Pixel 7"] }, grep: /@movil/ },
    ],
    webServer: [
        {
            command: "./e2e/start-backend.sh",
            url: `http://localhost:${API_PORT}/api/v1/services`,
            env: { E2E_API_PORT: API_PORT },
            reuseExistingServer: false,
            timeout: 60_000,
        },
        {
            // El build prerenderiza la portada con datos de la API: espera al backend
            command:
                `until curl -sf http://localhost:${API_PORT}/api/v1/services >/dev/null; do sleep 1; done; ` +
                `npx next build && npx next start -p ${WEB_PORT}`,
            url: `http://localhost:${WEB_PORT}`,
            env: { INTERNAL_API_URL: `http://localhost:${API_PORT}`, NEXT_DIST_DIR: ".next-e2e" },
            reuseExistingServer: false,
            timeout: 240_000,
        },
    ],
});

import { test, expect, type APIRequestContext, type Page } from "@playwright/test";
import { ADMIN, API_URL } from "./helpers";

/*
 * Editor del blog (docs/auditoria-agente-ia.md):
 * - C1: al editar, el artículo guardado se carga y guardar no lo borra.
 * - C5: un artículo nuevo es borrador y publicarlo exige aprobar la revisión.
 * Un solo login: el backend permite 5 intentos por minuto.
 */

async function login(page: Page) {
    await page.goto("/login");
    await page.getByLabel("Usuario").fill(ADMIN.user);
    await page.getByLabel("Contraseña").fill(ADMIN.password);
    await page.getByRole("button", { name: "Iniciar sesión" }).click();
    await expect(page).toHaveURL(/\/dashboard$/);
}

async function publicStatus(request: APIRequestContext, postId: string) {
    return (await request.get(`${API_URL}/api/v1/blog/posts/${postId}`)).status();
}

test("el editor carga el artículo, guarda borradores y publica solo con la revisión aprobada", async ({ page, request }) => {
    const title = `Lactancia materna E2E ${Date.now()}`;

    await login(page);
    await page.goto("/posts/new");
    await expect(page.getByText("Borrador: no se ve en la web")).toBeVisible();

    // Artículo nuevo con varios tipos de bloque
    await page.getByLabel("Título del artículo").fill(title);
    await page.getByLabel("Párrafo").fill("La leche materna protege al bebé.");
    await page.getByRole("button", { name: "+ Añadir Bloque" }).click();
    await page.getByRole("button", { name: "📋 Lista" }).click();
    await page.getByLabel("Lista, un elemento por línea").fill("- Ofrecer a libre demanda\n- Consultar dudas en control");
    await page.getByLabel("Categoría").fill("lactancia");

    // Guardar: queda como borrador, no visible en la web
    await page.getByRole("button", { name: "Guardar borrador" }).click();
    await expect(page).toHaveURL(/\/posts$/);
    const row = page.getByRole("row").filter({ hasText: title });
    await expect(row.getByText("Borrador")).toBeVisible();

    const editHref = await row.getByRole("link", { name: "Editar" }).getAttribute("href");
    const postId = editHref!.split("/").pop()!;
    expect(await publicStatus(request, postId)).toBe(404);

    // C1: al editar, aparecen el título, los bloques y los metadatos guardados
    await row.getByRole("link", { name: "Editar" }).click();
    await expect(page.getByLabel("Título del artículo")).toHaveValue(title);
    await expect(page.getByLabel("Párrafo")).toHaveValue("La leche materna protege al bebé.");
    await expect(page.getByLabel("Lista, un elemento por línea"))
        .toHaveValue("- Ofrecer a libre demanda\n- Consultar dudas en control");
    await expect(page.getByLabel("Categoría")).toHaveValue("lactancia");

    // C5: publicar exige marcar la aprobación
    await page.getByRole("button", { name: "Publicar…" }).click();
    const dialog = page.getByRole("dialog", { name: "Publicar artículo" });
    await expect(dialog).toBeVisible();
    const approve = dialog.getByRole("button", { name: "Aprobar y publicar" });
    await expect(approve).toBeDisabled();
    await dialog.getByRole("button", { name: "Cancelar" }).click();
    await expect(dialog).toBeHidden();
    expect(await publicStatus(request, postId)).toBe(404);

    await page.getByRole("button", { name: "Publicar…" }).click();
    await dialog.getByRole("checkbox", { name: /Revisé el texto completo/ }).check();
    await approve.click();
    await expect(page).toHaveURL(/\/posts$/);
    await expect(page.getByRole("row").filter({ hasText: title }).getByText("Publicado")).toBeVisible();

    // Guardar sin cambios no pierde el contenido, y el artículo ya se ve en la web
    const res = await request.get(`${API_URL}/api/v1/blog/posts/${postId}`);
    expect(res.status()).toBe(200);
    const published = (await res.json()).data;
    expect(published.content).toContain("La leche materna protege al bebé.");
    expect(published.content).toContain("<li>Ofrecer a libre demanda</li>");
    await page.goto(`/blog/${postId}`);
    await expect(page.getByRole("heading", { name: title })).toBeVisible();

    // Al volver a editarlo se muestra quién lo aprobó
    await page.goto(`/posts/${postId}`);
    await expect(page.getByText(new RegExp(`Publicado · revisado por ${ADMIN.user}`))).toBeVisible();
    await expect(page.getByRole("button", { name: "Guardar y mantener publicado…" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Referencias guardadas" })).toHaveCount(0);

    // Ida y vuelta HTML → bloques → HTML con formato que el editor debe conservar
    const token = await page.evaluate(() => localStorage.getItem("access_token"));
    const auth = { Authorization: `Bearer ${token}` };
    const tricky = await request.post(`${API_URL}/api/v1/admin/posts`, {
        headers: auth,
        data: {
            title: `Formato E2E ${Date.now()}`,
            content: [
                "<p>Uno<br>dos <a href=\"https://www.who.int\">OMS</a></p>",
                "<ol>\n<li>Primero</li>\n<li>Segundo</li>\n</ol>",
                "<blockquote>Línea A<br>Línea B</blockquote>",
                "<figure><img src=\"/api/v1/media/x.png\" alt=\"Bebé &quot;sano&quot;\"><figcaption>Bebé \"sano\"</figcaption></figure>",
                "<table><tbody><tr><td>Dato</td></tr></tbody></table>",
            ].join("\n"),
            references: JSON.stringify([{ title: "OMS: lactancia", url: "https://www.who.int" }]),
        },
    });
    expect(tricky.status()).toBe(201);
    const trickyId = (await tricky.json()).data.id;

    await page.goto(`/posts/${trickyId}`);
    await expect(page.getByText(/formato que el editor no maneja/)).toBeVisible();
    await expect(page.getByRole("heading", { name: "Referencias guardadas" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Referencias guardadas" }).getByText("OMS: lactancia")).toBeVisible();
    await page.getByRole("button", { name: "Guardar borrador" }).click();
    await expect(page).toHaveURL(/\/posts$/);

    const saved = (await (await request.get(`${API_URL}/api/v1/admin/posts/${trickyId}`, { headers: auth })).json()).data;
    expect(saved.content).toContain('<p>Uno<br>dos <a href="https://www.who.int"');
    expect(saved.content).toMatch(/<ol>\s*<li>Primero<\/li>\s*<li>Segundo<\/li>\s*<\/ol>/);
    expect(saved.content).toContain("<blockquote>Línea A<br>Línea B</blockquote>");
    expect(saved.content).toContain('alt="Bebé &quot;sano&quot;"');
    expect(saved.content).toContain("<p>Dato</p>");
    expect(saved.references).toContain("OMS: lactancia");

    // A5: en la web las referencias son una lista de enlaces, no el JSON guardado
    const publish = await request.put(`${API_URL}/api/v1/admin/posts/${trickyId}`, {
        headers: auth,
        data: {
            is_published: true, review_confirmed: true,
            references: JSON.stringify([
                { title: "OMS: lactancia", url: "https://www.who.int", snippet: "extracto" },
                { title: "Enlace no válido", url: "javascript:alert(1)" },
            ]),
        },
    });
    expect(publish.status()).toBe(200);
    await page.goto(`/blog/${trickyId}`);
    const references = page.getByRole("region", { name: "Referencias" });
    await expect(references.getByRole("listitem")).toHaveCount(2);
    await expect(references.getByRole("link", { name: "OMS: lactancia" })).toHaveAttribute("href", "https://www.who.int");
    await expect(references.getByRole("link")).toHaveCount(1);
    await expect(references).not.toContainText("snippet");
});

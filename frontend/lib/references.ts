/** Fuentes de un artículo del blog (`post.references`). */

export interface Reference {
    title: string;
    url?: string;
    snippet?: string;
}

/**
 * Lee las referencias guardadas. El editor las guarda como JSON; las antiguas pueden ser texto libre,
 * que se devuelve tal cual. Solo se conservan enlaces http(s). Sin referencias devuelve null.
 */
export function parseReferences(raw: string | null | undefined): Reference[] | string | null {
    if (!raw?.trim()) return null;
    let parsed: unknown;
    try {
        parsed = JSON.parse(raw);
    } catch {
        return raw;
    }
    if (!Array.isArray(parsed)) return raw;
    const refs = parsed
        .filter((r) => r && typeof r.title === "string" && r.title.trim())
        .map((r): Reference => ({
            title: r.title,
            ...(typeof r.url === "string" && /^https?:\/\//i.test(r.url) ? { url: r.url } : {}),
            ...(typeof r.snippet === "string" ? { snippet: r.snippet } : {}),
        }));
    return refs.length ? refs : null;
}

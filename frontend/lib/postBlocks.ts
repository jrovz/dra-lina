/**
 * Bloques del editor del blog y su conversión desde el HTML guardado.
 *
 * El editor guarda el artículo como HTML (ver `serializeToHTML` en el editor). Al editar un
 * artículo hay que volver a convertir ese HTML en bloques: esta función es la inversa.
 * Lo que no corresponda a un tipo de bloque conocido se conserva como párrafo de texto.
 */

export type BlockType = "paragraph" | "heading" | "subheading" | "image" | "list" | "quote";

export interface Block {
    id: string;
    type: BlockType;
    content: string;
    imageUrl?: string;
    caption?: string;
    /** Lista numerada (<ol>) en vez de viñetas */
    ordered?: boolean;
}

export interface ParsedPost {
    blocks: Block[];
    /** true si había formato que el editor no maneja (tablas, código...) y se pasó a texto */
    lossy: boolean;
}

/** Escapa texto para meterlo en HTML o en el valor de un atributo. */
export function escapeHtml(text: string): string {
    return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

// Elementos en línea: si aparecen sueltos (sin <p>), se agrupan en un párrafo con su formato
const INLINE_TAGS = new Set(["a", "strong", "b", "em", "i", "u", "span", "code", "br", "small", "sub", "sup", "mark"]);

/** Contenido interno de un elemento, con los `<br>` convertidos en saltos de línea. */
function innerWithBreaks(el: Element): string {
    return el.innerHTML.replace(/<br\s*\/?>/gi, "\n").trim();
}

function listContent(el: Element): string {
    // Cada elemento debe quedar en una sola línea: el editor separa los elementos por línea
    return Array.from(el.querySelectorAll(":scope > li"))
        .map((li) => li.innerHTML.replace(/\s*\n\s*/g, " ").trim())
        .filter(Boolean)
        .map((item) => `- ${item}`)
        .join("\n");
}

/** Convierte el HTML de un artículo en bloques del editor. Solo funciona en el navegador. */
export function htmlToBlocks(html: string, makeId: () => string): ParsedPost {
    const doc = new DOMParser().parseFromString(`<body>${html || ""}</body>`, "text/html");
    const blocks: Block[] = [];
    let lossy = false;
    const add = (block: Omit<Block, "id">) => {
        if (block.type === "image" ? block.imageUrl : block.content) blocks.push({ id: makeId(), ...block });
    };

    // Texto y etiquetas en línea sueltos se acumulan en un mismo párrafo
    let inline = doc.createElement("div");
    const flushInline = () => {
        add({ type: "paragraph", content: innerWithBreaks(inline) });
        inline = doc.createElement("div");
    };

    for (const node of Array.from(doc.body.childNodes)) {
        const isInline = node.nodeType === Node.TEXT_NODE
            || (node.nodeType === Node.ELEMENT_NODE && INLINE_TAGS.has((node as Element).tagName.toLowerCase()));
        if (isInline) {
            inline.appendChild(node.cloneNode(true));
            continue;
        }
        flushInline();
        if (node.nodeType !== Node.ELEMENT_NODE) continue;
        const el = node as Element;

        switch (el.tagName.toLowerCase()) {
            case "p":
                add({ type: "paragraph", content: innerWithBreaks(el) });
                break;
            case "h1":
            case "h2":
                add({ type: "heading", content: el.innerHTML.trim() });
                break;
            case "h3":
            case "h4":
            case "h5":
            case "h6":
                add({ type: "subheading", content: el.innerHTML.trim() });
                break;
            case "ul":
            case "ol":
                add({ type: "list", content: listContent(el), ordered: el.tagName.toLowerCase() === "ol" });
                break;
            case "blockquote":
                add({ type: "quote", content: innerWithBreaks(el) });
                break;
            case "figure":
            case "img": {
                const img = el.tagName.toLowerCase() === "img" ? el : el.querySelector("img");
                const caption = el.querySelector("figcaption")?.textContent?.trim() || img?.getAttribute("alt") || "";
                add({ type: "image", content: "", imageUrl: img?.getAttribute("src") || "", caption });
                break;
            }
            default:
                // Etiqueta que el editor no maneja (tabla, código, línea...): se conserva el texto
                // como párrafo y se avisa, porque al guardar se pierde ese formato
                lossy = true;
                add({ type: "paragraph", content: escapeHtml((el.textContent || "").trim()) });
        }
    }
    flushInline();
    return {
        blocks: blocks.length ? blocks : [{ id: makeId(), type: "paragraph", content: "" }],
        lossy,
    };
}

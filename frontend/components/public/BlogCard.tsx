import Link from "next/link";
import type { BlogPostListItem } from "@/lib/types";
import { format } from "date-fns";
import { es } from "date-fns/locale";

export default function BlogCard({ post }: { post: BlogPostListItem }) {
    const slug = post.slug || String(post.id);
    const date = post.created_at
        ? format(new Date(post.created_at), "d 'de' MMMM 'de' yyyy", { locale: es })
        : "";

    return (
        <article className="group relative flex h-full flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white transition-colors hover:border-indigo-300">
            {post.featured_image_url && (
                <div className="aspect-[16/9] bg-slate-100">
                    {/* eslint-disable-next-line @next/next/no-img-element -- imágenes servidas por la API */}
                    <img src={post.featured_image_url} alt="" className="h-full w-full object-cover" />
                </div>
            )}
            <div className="flex flex-1 flex-col p-5">
                {post.category && <p className="text-sm font-bold text-indigo-700">{post.category}</p>}
                <h2 className="mt-1 text-xl font-bold leading-snug text-slate-900">
                    {/* El enlace cubre toda la tarjeta, pero su nombre accesible es solo el título */}
                    <Link href={`/blog/${slug}`} className="after:absolute after:inset-0 group-hover:text-indigo-700">
                        {post.title}
                    </Link>
                </h2>
                {date && <p className="mt-auto pt-3 text-sm text-slate-600">{date}</p>}
            </div>
        </article>
    );
}

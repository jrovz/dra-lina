import { fetchPostBySlug } from "@/lib/api";
import { parseReferences } from "@/lib/references";
import { notFound } from "next/navigation";
import type { Metadata } from "next";
import { format } from "date-fns";
import { es } from "date-fns/locale";

type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
    const { slug } = await params;
    try {
        const { data: post } = await fetchPostBySlug(slug);
        return {
            title: post.title,
            description: post.seo_keywords || post.title,
            openGraph: {
                title: post.title,
                images: post.featured_image_url ? [post.featured_image_url] : [],
                type: "article",
            },
        };
    } catch {
        return { title: "Post no encontrado" };
    }
}

export default async function PostPage({ params }: Props) {
    const { slug } = await params;
    let post;

    try {
        const res = await fetchPostBySlug(slug);
        post = res.data;
    } catch {
        notFound();
    }

    if (!post) notFound();

    const references = parseReferences(post.references);
    const date = post.created_at
        ? format(new Date(post.created_at), "d 'de' MMMM, yyyy", { locale: es })
        : "";

    return (
        <div className="pt-28 pb-16 md:pt-32 md:pb-24">
            <article className="mx-auto max-w-[44rem] px-5 sm:px-6">
                {post.category && (
                    <p className="font-bold text-indigo-700">{post.category}</p>
                )}
                <h1 className="mt-2 text-4xl sm:text-5xl font-extrabold tracking-tight text-slate-900 leading-[1.1] text-balance">
                    {post.title}
                </h1>
                {date && (
                    <p className="mt-4 text-slate-600">Publicado el {date}</p>
                )}

                {post.featured_image_url && (
                    <div className="mt-8 aspect-video rounded-2xl overflow-hidden">
                        <img
                            src={post.featured_image_url}
                            alt=""
                            className="w-full h-full object-cover"
                        />
                    </div>
                )}

                <div
                    className="mt-10 prose prose-slate prose-lg max-w-none break-words prose-headings:font-extrabold prose-headings:tracking-tight prose-headings:text-slate-900 prose-a:text-indigo-700 prose-a:underline-offset-4 prose-img:rounded-2xl prose-blockquote:border-l-indigo-300 prose-blockquote:not-italic prose-li:marker:text-indigo-600"
                    dangerouslySetInnerHTML={{ __html: post.content }}
                />

                {references && (
                    <section aria-labelledby="referencias" className="mt-10 pt-6 border-t border-slate-200">
                        <h2 id="referencias" className="font-bold text-slate-900">Referencias</h2>
                        {typeof references === "string" ? (
                            <p className="mt-2 text-sm text-slate-600 whitespace-pre-line break-words">{references}</p>
                        ) : (
                            <ol className="mt-2 list-decimal space-y-2 pl-5 text-sm text-slate-600 break-words">
                                {references.map((ref, i) => (
                                    <li key={i}>
                                        {ref.url ? (
                                            <a href={ref.url} target="_blank" rel="noopener noreferrer"
                                                className="text-indigo-700 underline underline-offset-2 hover:text-indigo-900">
                                                {ref.title}
                                            </a>
                                        ) : ref.title}
                                    </li>
                                ))}
                            </ol>
                        )}
                    </section>
                )}
            </article>
        </div>
    );
}

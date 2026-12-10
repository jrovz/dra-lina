import Link from "next/link";
import { fetchPosts } from "@/lib/api";
import type { BlogPostListItem } from "@/lib/types";
import BlogCard from "@/components/public/BlogCard";
import { StaggerContainer, StaggerItem } from "@/components/animations/AnimatedSection";

export const metadata = {
    title: "Blog de salud",
    description: "Artículos sobre medicina, ecografía y salud familiar escritos por la Dra. Lina María Valencia.",
};

export default async function BlogPage({
    searchParams,
}: {
    searchParams: Promise<{ page?: string; category?: string }>;
}) {
    const params = await searchParams;
    const page = Number(params.page) || 1;
    const category = params.category;

    let posts: BlogPostListItem[] = [];
    let pagination = { page: 1, per_page: 10, total: 0, pages: 0 };

    try {
        const res = await fetchPosts(page, category);
        posts = res.data;
        pagination = res.pagination;
    } catch { /* API unavailable */ }

    return (
        <div className="pt-28 pb-16 md:pt-32 md:pb-24">
            <div className="mx-auto max-w-6xl px-5 sm:px-6">
                <h1 className="text-4xl font-extrabold tracking-tight text-slate-900">Blog de salud</h1>
                <p className="mt-3 max-w-2xl text-lg text-slate-600">
                    Artículos sobre embarazo, crianza, ecografía y bienestar familiar.
                </p>

                {posts.length > 0 ? (
                    <>
                        <StaggerContainer as="ul" className="mt-10 grid gap-6 md:grid-cols-2 lg:grid-cols-3">
                            {posts.map((post) => (
                                <StaggerItem as="li" key={post.id}><BlogCard post={post} /></StaggerItem>
                            ))}
                        </StaggerContainer>

                        {/* Pagination */}
                        {pagination.pages > 1 && (
                            <nav aria-label="Páginas del blog" className="mt-12 flex justify-center gap-2">
                                {Array.from({ length: pagination.pages }, (_, i) => i + 1).map((p) => (
                                    <Link
                                        key={p}
                                        aria-current={p === pagination.page ? "page" : undefined}
                                        aria-label={`Página ${p}`}
                                        href={`/blog?page=${p}${category ? `&category=${category}` : ""}`}
                                        className={`inline-flex min-h-11 min-w-11 items-center justify-center rounded-full font-bold transition-colors ${p === pagination.page
                                            ? "bg-indigo-700 text-white"
                                            : "text-slate-700 hover:bg-slate-100"
                                            }`}
                                    >
                                        {p}
                                    </Link>
                                ))}
                            </nav>
                        )}
                    </>
                ) : (
                    <p className="mt-12 text-lg text-slate-600">Todavía no hay artículos publicados.</p>
                )}
            </div>
        </div>
    );
}

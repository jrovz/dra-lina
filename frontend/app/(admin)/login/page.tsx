"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { login, ApiError } from "@/lib/api";
import { useAuthStore } from "@/lib/store";

export default function LoginPage() {
    const [username, setUsername] = useState("");
    const [password, setPassword] = useState("");
    const [error, setError] = useState("");
    const [loading, setLoading] = useState(false);
    const router = useRouter();
    const setAuth = useAuthStore((s) => s.setAuth);

    async function handleSubmit(e: React.FormEvent) {
        e.preventDefault();
        setError("");
        if (!username.trim() || !password) {
            setError("Escribe tu usuario y tu contraseña.");
            return;
        }
        setLoading(true);
        try {
            const res = await login(username.trim(), password);
            if (res.user.role !== "admin") {
                setError("Esta cuenta no tiene acceso al panel de administración.");
                return;
            }
            setAuth(res.user, res.access_token, res.refresh_token);
            router.push("/dashboard");
        } catch (err) {
            setError(
                err instanceof ApiError && err.status === 429
                    ? "Demasiados intentos. Espera un minuto y vuelve a intentarlo."
                    : "Usuario o contraseña incorrectos."
            );
        } finally {
            setLoading(false);
        }
    }

    const field = "mt-2 w-full min-h-12 rounded-xl border border-slate-300 bg-white px-4 text-slate-900 focus:border-indigo-600";

    return (
        <div className="flex min-h-screen items-center justify-center bg-slate-50 px-5">
            <div className="w-full max-w-sm">
                <h1 className="text-3xl font-extrabold tracking-tight text-slate-900">Panel de la Dra. Lina</h1>
                <p className="mt-2 text-slate-600">Inicia sesión para gestionar citas, horarios y el blog.</p>

                <form onSubmit={handleSubmit} noValidate className="mt-8 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                    <div>
                        <label htmlFor="usuario" className="block font-bold text-slate-900">Usuario</label>
                        <input id="usuario" type="text" autoComplete="username" value={username}
                            onChange={(e) => setUsername(e.target.value)} className={field}
                            aria-describedby={error ? "error-login" : undefined} />
                    </div>
                    <div className="mt-5">
                        <label htmlFor="clave" className="block font-bold text-slate-900">Contraseña</label>
                        <input id="clave" type="password" autoComplete="current-password" value={password}
                            onChange={(e) => setPassword(e.target.value)} className={field}
                            aria-describedby={error ? "error-login" : undefined} />
                    </div>
                    {error && (
                        <p id="error-login" role="alert" className="mt-4 rounded-xl border border-red-200 bg-red-50 p-3 font-medium text-red-800">
                            {error}
                        </p>
                    )}
                    <button type="submit" disabled={loading}
                        className="mt-6 inline-flex min-h-12 w-full items-center justify-center rounded-full bg-gradient-to-r from-indigo-600 to-violet-600 font-bold text-white hover:from-indigo-700 hover:to-violet-700 disabled:opacity-60">
                        {loading ? "Entrando…" : "Iniciar sesión"}
                    </button>
                </form>
            </div>
        </div>
    );
}

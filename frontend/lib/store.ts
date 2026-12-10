/**
 * Global auth state with Zustand.
 * Persists JWT tokens in localStorage.
 */
import { create } from 'zustand';
import type { AuthUser } from './types';

interface AuthState {
    user: AuthUser | null;
    isAuthenticated: boolean;
    /** true cuando ya se leyó localStorage (antes de eso no se sabe si hay sesión) */
    hydrated: boolean;
    setAuth: (user: AuthUser, accessToken: string, refreshToken: string) => void;
    clearAuth: () => void;
    hydrate: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
    user: null,
    isAuthenticated: false,
    hydrated: false,

    setAuth: (user, accessToken, refreshToken) => {
        localStorage.setItem('access_token', accessToken);
        localStorage.setItem('refresh_token', refreshToken);
        localStorage.setItem('user', JSON.stringify(user));
        set({ user, isAuthenticated: true, hydrated: true });
    },

    clearAuth: () => {
        localStorage.removeItem('access_token');
        localStorage.removeItem('refresh_token');
        localStorage.removeItem('user');
        set({ user: null, isAuthenticated: false });
    },

    hydrate: () => {
        if (typeof window === 'undefined') return;
        const stored = localStorage.getItem('user');
        const token = localStorage.getItem('access_token');
        let user: AuthUser | null = null;
        try {
            user = stored && token ? JSON.parse(stored) : null;
        } catch { /* dato corrupto: sin sesión */ }
        set({ user, isAuthenticated: !!user, hydrated: true });
    },
}));

/**
 * API client with JWT interceptor.
 * In dev: SSR uses direct Flask URL, client uses Next.js rewrites proxy.
 * In prod: same domain via Nginx.
 */

const API_BASE =
    typeof window === 'undefined'
        ? (process.env.INTERNAL_API_URL || 'http://localhost:5000')
        : (process.env.NEXT_PUBLIC_API_URL || '');

/**
 * `session: false` para peticiones que no dependen de la sesión guardada (el login):
 * no se envía el token ni se trata un 401 como "sesión caducada", así el error
 * de credenciales llega al formulario en vez de recargar la página.
 * `timeoutMs` alarga la espera en el navegador (las llamadas de IA tardan minutos).
 */
async function request<T>(
    endpoint: string,
    options: RequestInit = {},
    { session = true, timeoutMs: clientTimeoutMs = 30000 }: { session?: boolean; timeoutMs?: number } = {}
): Promise<T> {
    const url = `${API_BASE}${endpoint}`;

    const headers: Record<string, string> = {
        'Content-Type': 'application/json',
        ...(options.headers as Record<string, string>),
    };

    // Attach JWT if available (client-side only)
    if (session && typeof window !== 'undefined') {
        const token = localStorage.getItem('access_token');
        if (token) {
            headers['Authorization'] = `Bearer ${token}`;
        }
    }
    // Timeout: 5s for SSR; 30s (or the per-call value) for client
    const timeoutMs = typeof window === 'undefined' ? 5000 : clientTimeoutMs;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);

    const res = await fetch(url, { ...options, headers, signal: controller.signal });
    clearTimeout(timer);

    if (session && res.status === 401 && typeof window !== 'undefined') {
        // Try refresh
        const refreshed = await tryRefreshToken();
        if (refreshed) {
            headers['Authorization'] = `Bearer ${localStorage.getItem('access_token')}`;
            const retry = await fetch(url, { ...options, headers });
            if (!retry.ok) throw new ApiError(retry.status, await retry.text());
            return retry.json();
        }
        // Redirect to login
        window.location.href = '/login';
        throw new ApiError(401, 'Session expired');
    }

    if (!res.ok) {
        const body = await res.text();
        throw new ApiError(res.status, body);
    }

    return res.json();
}

async function tryRefreshToken(): Promise<boolean> {
    const refreshToken = localStorage.getItem('refresh_token');
    if (!refreshToken) return false;

    try {
        const res = await fetch(`${API_BASE}/api/v1/auth/refresh`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${refreshToken}`,
            },
        });
        if (res.ok) {
            const data = await res.json();
            localStorage.setItem('access_token', data.access_token);
            return true;
        }
    } catch { /* ignore */ }

    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    return false;
}

export class ApiError extends Error {
    status: number;
    body: string;
    constructor(status: number, body: string) {
        super(`API Error ${status}: ${body}`);
        this.status = status;
        this.body = body;
    }
}

// --- Public Endpoints ---

import type {
    StaffConsentChannel,
    PaginatedResponse, ApiResponse, BlogPostListItem, BlogPost, BlogPostInput,
    Doctor, Service, LoginResponse, DashboardStats, Appointment, TaskStatus,
    NextSlot, DoctorSchedule, ScheduleBlock, ClosedReason, ConsentInfo, GuardianInput,
    PatientSummary, PatientFile, PatientData, GuardianData,
    DataRequestOptions, DataRequestInput, DataRequestReceipt, DataRequestItem,
    PrivacyPolicy
} from './types';

export async function fetchPosts(page = 1, category?: string) {
    const params = new URLSearchParams({ page: String(page) });
    if (category) params.set('category', category);
    return request<PaginatedResponse<BlogPostListItem>>(`/api/v1/blog/posts?${params}`);
}

export async function fetchPostBySlug(slug: string) {
    return request<ApiResponse<BlogPost>>(`/api/v1/blog/posts/${slug}`);
}

export async function fetchDoctors() {
    return request<ApiResponse<Doctor[]>>('/api/v1/doctors');
}

export async function fetchNextSlot() {
    return request<ApiResponse<NextSlot | null>>('/api/v1/next-slot');
}

export async function fetchDoctorSlots(doctorId: number, date: string, serviceId: number) {
    const params = new URLSearchParams({ date, service_id: String(serviceId) });
    return request<ApiResponse<string[]> & { max_date: string; closed: ClosedReason; holiday: string | null }>(`/api/v1/doctors/${doctorId}/slots?${params}`);
}

export async function fetchServices() {
    return request<ApiResponse<Service[]>>('/api/v1/services');
}

export async function fetchPrivacyPolicy() {
    return request<{ data: PrivacyPolicy }>('/api/v1/privacy/policy');
}

export async function fetchConsentInfo() {
    return request<{ data: ConsentInfo }>('/api/v1/privacy/consent');
}

// --- Solicitudes de los titulares (Ley 1581) ---

export async function fetchDataRequestOptions() {
    return request<{ data: DataRequestOptions }>('/api/v1/privacy/requests/options');
}

export async function createDataRequest(data: DataRequestInput) {
    return request<{ data: DataRequestReceipt }>('/api/v1/privacy/requests', {
        method: 'POST', body: JSON.stringify(data),
    });
}

export async function fetchAdminDataRequests(status = 'open', page = 1) {
    const params = new URLSearchParams({ status, page: String(page) });
    return request<PaginatedResponse<DataRequestItem> & { statuses: { value: string; label: string }[] }>(
        `/api/v1/admin/privacy/requests?${params}`);
}

export async function fetchAdminDataRequest(id: number) {
    return request<{ data: DataRequestItem }>(`/api/v1/admin/privacy/requests/${id}`);
}

export async function updateDataRequest(id: number, data: {
    status?: string; response_summary?: string; patient_id?: number | null; extend?: { reason: string };
}) {
    return request<{ data: DataRequestItem }>(`/api/v1/admin/privacy/requests/${id}`, {
        method: 'PUT', body: JSON.stringify(data),
    });
}

export async function createAppointment(data: {
    name: string; document_id: string; phone?: string; age: number;
    email?: string; service_id: number; doctor_id: number; date: string; time: string;
    is_minor: boolean;
    guardian?: GuardianInput;
    consent: { policy_version: string; general: boolean; sensitive: boolean; reminders: boolean };
}) {
    return request<{ data: Appointment }>('/api/v1/appointments', {
        method: 'POST', body: JSON.stringify(data),
    });
}

// --- Auth ---

export async function login(username: string, password: string) {
    return request<LoginResponse>('/api/v1/auth/login', {
        method: 'POST', body: JSON.stringify({ username, password }),
    }, { session: false });
}

export async function logout() {
    // Se envía también el refresh token para que el servidor lo revoque.
    const refresh_token = localStorage.getItem('refresh_token');
    return request<{ message: string }>('/api/v1/auth/logout', {
        method: 'DELETE',
        body: JSON.stringify({ refresh_token }),
    });
}

export async function fetchMe() {
    return request<{ id: number; username: string; role: string; email: string | null }>('/api/v1/auth/me');
}

// --- Admin ---

export async function fetchDashboardStats() {
    return request<ApiResponse<DashboardStats>>('/api/v1/admin/dashboard/stats');
}

export async function fetchAdminPosts(page = 1) {
    return request<PaginatedResponse<BlogPostListItem>>(`/api/v1/admin/posts?page=${page}`);
}

/** Artículo completo, publicado o borrador, para cargarlo en el editor. */
export async function fetchAdminPost(id: number) {
    return request<ApiResponse<BlogPost>>(`/api/v1/admin/posts/${id}`);
}

export async function createPost(data: BlogPostInput) {
    return request<ApiResponse<BlogPost>>('/api/v1/admin/posts', {
        method: 'POST', body: JSON.stringify(data),
    });
}

export async function updatePost(id: number, data: BlogPostInput) {
    return request<ApiResponse<BlogPost>>(`/api/v1/admin/posts/${id}`, {
        method: 'PUT', body: JSON.stringify(data),
    });
}

export async function deletePost(id: number) {
    return request<{ message: string }>(`/api/v1/admin/posts/${id}`, { method: 'DELETE' });
}

export async function fetchAdminDoctors() {
    return request<ApiResponse<Doctor[]>>('/api/v1/admin/doctors');
}

export async function createDoctor(data: { name: string; username: string; password: string; specialty: string; color?: string; bio?: string }) {
    return request<ApiResponse<Doctor>>('/api/v1/admin/doctors', {
        method: 'POST', body: JSON.stringify(data),
    });
}

/** Sin `password`, el médico conserva la que tenía. */
export async function updateDoctor(id: number, data: { name: string; username: string; password?: string; specialty: string; bio: string }) {
    return request<ApiResponse<Doctor>>(`/api/v1/admin/doctors/${id}`, {
        method: 'PUT', body: JSON.stringify(data),
    });
}

export async function deleteDoctor(id: number) {
    return request<{ message: string }>(`/api/v1/admin/doctors/${id}`, { method: 'DELETE' });
}

export async function fetchAdminAppointments(page = 1, doctorId?: number, status?: string, sicmePending = false) {
    const params = new URLSearchParams({ page: String(page) });
    if (doctorId) params.set('doctor_id', String(doctorId));
    if (status) params.set('status', status);
    if (sicmePending) params.set('sicme', 'pendientes');
    return request<PaginatedResponse<Appointment>>(`/api/v1/admin/appointments?${params}`);
}

// --- Pacientes (habeas data) ---

export async function fetchAdminPatients(page = 1, q = '') {
    const params = new URLSearchParams({ page: String(page) });
    if (q.trim()) params.set('q', q.trim());
    return request<PaginatedResponse<PatientSummary>>(`/api/v1/admin/patients?${params}`);
}

export async function fetchPatientFile(id: number) {
    return request<{ data: PatientFile }>(`/api/v1/admin/patients/${id}`);
}

export async function updatePatient(id: number, data: Partial<Pick<PatientData, 'name' | 'document_id' | 'phone' | 'email' | 'age'>>) {
    return request<{ data: PatientFile }>(`/api/v1/admin/patients/${id}`, {
        method: 'PUT', body: JSON.stringify(data),
    });
}

export async function updateGuardian(id: number, data: Partial<Omit<GuardianData, 'id' | 'relationship_label' | 'accompanies'>>) {
    return request<{ data: PatientFile }>(`/api/v1/admin/guardians/${id}`, {
        method: 'PUT', body: JSON.stringify(data),
    });
}

export async function revokePatientConsent(id: number) {
    return request<{ data: PatientFile & { revoked: number } }>(`/api/v1/admin/patients/${id}/revoke-consent`, { method: 'POST' });
}

export async function anonymizePatient(id: number, confirm: string) {
    return request<{ data: PatientFile & { cancelled_appointments: number } }>(`/api/v1/admin/patients/${id}/anonymize`, {
        method: 'POST', body: JSON.stringify({ confirm }),
    });
}

/** Descarga el JSON con todos los datos del titular (respuesta a una consulta, Ley 1581). */
export async function downloadPatientExport(id: number) {
    const data = await request<unknown>(`/api/v1/admin/patients/${id}/export`);
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `datos-paciente-${id}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
}

/** Horas libres para una cita nueva, sin la antelación máxima de la web. */
export async function fetchAdminSlots(doctorId: number, serviceId: number, date: string) {
    const params = new URLSearchParams({ date, service_id: String(serviceId) });
    return request<ApiResponse<string[]> & { closed: ClosedReason; closed_detail: string | null }>(
        `/api/v1/admin/doctors/${doctorId}/slots?${params}`);
}

/** Cita tomada por el consultorio, o traída de SICME (`from_sicme`, sin autorización). */
export async function createAdminAppointment(data: {
    name: string; document_id: string; phone?: string; email?: string; age: number; is_minor: boolean;
    service_id: number; doctor_id: number; date: string; time: string;
    from_sicme?: boolean;
    guardian?: GuardianInput;
    consent?: { policy_version: string; general: boolean; sensitive: boolean; reminders: boolean; channel: StaffConsentChannel };
}) {
    return request<ApiResponse<{ id: number; status: string; start_time: string }>>('/api/v1/admin/appointments', {
        method: 'POST', body: JSON.stringify(data),
    });
}

export async function updateAppointmentStatus(id: number, status: string) {
    return request<ApiResponse<{ id: number; status: string }>>(`/api/v1/admin/appointments/${id}`, {
        method: 'PUT', body: JSON.stringify({ status }),
    });
}

/** Anota que SICME ya refleja la cita tal como se ve en pantalla (409 si cambió). Con undo, la deja como no registrada. */
export async function markSicme({ id, start_time, doctor_id, status }: Appointment, undo = false) {
    return request<ApiResponse<{ id: number }>>(`/api/v1/admin/appointments/${id}/sicme`, {
        method: 'POST', body: JSON.stringify({ start_time, doctor_id, status, undo }),
    });
}

/** Horas a las que se puede mover una cita (no cuenta la propia cita como ocupada). */
export async function fetchRescheduleSlots(id: number, date: string, doctorId: number) {
    const params = new URLSearchParams({ date, doctor_id: String(doctorId) });
    return request<ApiResponse<string[]> & { closed: ClosedReason; closed_detail: string | null }>(
        `/api/v1/admin/appointments/${id}/slots?${params}`);
}

export async function rescheduleAppointment(id: number, data: { date: string; time: string; doctor_id: number }) {
    return request<ApiResponse<{ id: number; start_time: string; doctor_id: number; status: string }>>(
        `/api/v1/admin/appointments/${id}/reschedule`, { method: 'POST', body: JSON.stringify(data) });
}

export async function fetchAdminServices() {
    return request<ApiResponse<Service[]>>('/api/v1/admin/services');
}

export async function createService(data: { name: string; price: number; duration_minutes?: number }) {
    return request<ApiResponse<Service>>('/api/v1/admin/services', {
        method: 'POST', body: JSON.stringify(data),
    });
}

export async function deleteService(id: number) {
    return request<{ message: string }>(`/api/v1/admin/services/${id}`, { method: 'DELETE' });
}

// --- AI ---
// Sin modelo, el backend usa el de su configuración. Las llamadas de IA esperan
// hasta 180 s (el backend corta cada petición a Claude a los 150 s).

const AI_TIMEOUT_MS = 180_000;

export async function aiResearch(topic: string, model?: string) {
    return request<{ research: unknown }>('/api/v1/ai/research', {
        method: 'POST', body: JSON.stringify({ topic, model }),
    }, { timeoutMs: AI_TIMEOUT_MS });
}

export async function aiGenerateDraft(topic: string, model?: string, research?: unknown) {
    return request<{ content: unknown }>('/api/v1/ai/generate-draft', {
        method: 'POST', body: JSON.stringify({ topic, model, research }),
    }, { timeoutMs: AI_TIMEOUT_MS });
}

export async function aiGenerateImage(title: string, model?: string) {
    return request<{ image_url: string }>('/api/v1/ai/generate-image', {
        method: 'POST', body: JSON.stringify({ title, model }),
    }, { timeoutMs: AI_TIMEOUT_MS });
}

export async function aiRefineBlock(content: string, action: string, context = '', model?: string) {
    return request<{ refined_content: string }>('/api/v1/ai/refine-block', {
        method: 'POST', body: JSON.stringify({ content, action, context, model }),
    }, { timeoutMs: AI_TIMEOUT_MS });
}

export async function aiSeoAnalyze(title: string, content: string, keywords: string[] = []) {
    return request<unknown>('/api/v1/ai/seo-analyze', {
        method: 'POST', body: JSON.stringify({ title, content, keywords }),
    });
}

// --- Tasks (Celery polling) ---

export async function fetchTaskStatus(taskId: string) {
    return request<TaskStatus>(`/api/v1/tasks/${taskId}`);
}

// --- Horarios de médicos (admin) ---

export async function fetchDoctorSchedule(doctorId: number) {
    return request<ApiResponse<DoctorSchedule>>(`/api/v1/admin/doctors/${doctorId}/schedule`);
}

export async function updateDoctorSchedule(doctorId: number, schedule: DoctorSchedule) {
    return request<ApiResponse<DoctorSchedule>>(`/api/v1/admin/doctors/${doctorId}/schedule`, {
        method: 'PUT', body: JSON.stringify(schedule),
    });
}

export async function fetchScheduleBlocks() {
    return request<ApiResponse<ScheduleBlock[]>>('/api/v1/admin/schedule-blocks');
}

export async function createScheduleBlock(data: { doctor_id: number | null; start_date: string; end_date: string; reason?: string }) {
    return request<ApiResponse<ScheduleBlock>>('/api/v1/admin/schedule-blocks', {
        method: 'POST', body: JSON.stringify(data),
    });
}

export async function deleteScheduleBlock(id: number) {
    return request<{ message: string }>(`/api/v1/admin/schedule-blocks/${id}`, { method: 'DELETE' });
}

/** Mensaje legible de un error de la API (el backend responde {"error": "..."}). */
export function apiErrorMessage(err: unknown, fallback = 'Algo salió mal. Inténtalo de nuevo.'): string {
    if (err instanceof ApiError) {
        if (err.status === 429) return 'Demasiadas solicitudes. Espera unos minutos e inténtalo de nuevo.';
        try {
            const body = JSON.parse(err.body);
            if (body && typeof body.error === 'string') return body.error;
        } catch { /* cuerpo no JSON */ }
    }
    return fallback;
}

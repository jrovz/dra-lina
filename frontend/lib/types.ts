/**
 * TypeScript types mirroring the Flask backend Marshmallow schemas.
 */

export interface BlogPost {
    id: number;
    title: string;
    slug: string | null;
    content: string;
    featured_image_url: string;
    seo_keywords: string;
    references: string;
    category: string | null;
    created_at: string;
    updated_at: string;
    is_published: boolean;
}

export interface BlogPostListItem {
    id: number;
    title: string;
    slug: string | null;
    featured_image_url: string;
    category: string | null;
    created_at: string;
    is_published: boolean;
}

export interface Doctor {
    id: number;
    username: string;
    name: string;
    specialty: string;
    bio: string;
    color: string;
}

export interface Service {
    id: number;
    name: string;
    duration_minutes: number;
    price: number;
}

export interface Appointment {
    id: number;
    patient_name: string;
    service_name: string;
    doctor_name: string;
    start_time: string;
    status: string;
    is_minor: boolean;
    patient_id?: number;
    patient_document?: string;
    /** Contacto para confirmar: el paciente, o su responsable legal si es menor */
    contact_name?: string | null;
    contact_phone?: string | null;
    contact_relationship?: string | null;
    guardian_accompanies?: boolean | null;
    created_at: string;
}

/** Textos de autorización (Ley 1581) que sirve la API: una sola fuente con lo que se registra. */
export interface ConsentInfo {
    policy_version: string;
    texts: { general: string; sensitive: string; reminders: string; guardian_declaration: string };
    document_types: { value: string; label: string }[];
    relationships: { value: string; label: string }[];
    adult_age: number;
}

export interface GuardianInput {
    full_name: string;
    document_type: string;
    document_number: string;
    relationship: string;
    relationship_detail?: string;
    phone: string;
    email?: string;
    accompanies: boolean;
}

export interface DashboardStats {
    appointments_today: number;
    appointments_pending: number;
    posts_published: number;
    posts_draft: number;
    doctors_count: number;
    patients_count: number;
    minors_today: number;
}

export interface AuthUser {
    id: number;
    username: string;
    role: string;
    email: string | null;
}

export interface LoginResponse {
    access_token: string;
    refresh_token: string;
    user: AuthUser;
}

export interface Pagination {
    page: number;
    per_page: number;
    total: number;
    pages: number;
}

export interface PaginatedResponse<T> {
    data: T[];
    pagination: Pagination;
}

export interface ApiResponse<T> {
    data: T;
}

export interface TaskStatus {
    task_id: string;
    state: 'PENDING' | 'STARTED' | 'SUCCESS' | 'FAILURE';
    status: string;
    result?: unknown;
    error?: string;
}

export interface NextSlot {
    date: string;      // YYYY-MM-DD
    time: string;      // HH:MM
    doctor_id: number;
    doctor_name: string;
    service_id: number;
    service_name: string;
}

export interface DaySchedule {
    day_of_week: number;   // 0 = lunes
    is_active: boolean;
    start_time: string | null;
    end_time: string | null;
}

// --- Pacientes (habeas data, fase D) ---

export interface PatientData {
    id: number;
    name: string;
    document_id: string;
    phone: string | null;
    email: string | null;
    age: number;
    created_at: string | null;
    updated_at: string | null;
    anonymized_at: string | null;
}

export interface PatientSummary extends PatientData {
    appointments_count: number;
    last_appointment: string | null;
    has_minor_appointments: boolean;
    consent_active: boolean;
}

export interface GuardianData {
    id: number;
    full_name: string;
    document_type: string;
    document_number: string;
    relationship: string;
    relationship_label: string | null;
    relationship_detail: string | null;
    phone: string | null;
    email: string | null;
    accompanies: boolean;
}

export interface PatientFile {
    patient: PatientData;
    appointments: {
        id: number;
        start_time: string | null;
        service_name: string | null;
        doctor_name: string | null;
        status: string;
        is_minor: boolean;
        guardian: GuardianData | null;
        created_at: string | null;
    }[];
    consents: {
        id: number;
        appointment_id: number | null;
        policy_version: string;
        scope_general: boolean;
        scope_sensitive: boolean;
        scope_reminders: boolean;
        granted_by: string;
        guardian_name: string | null;
        granted_at: string | null;
        revoked_at: string | null;
    }[];
}

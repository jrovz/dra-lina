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
    /** Usuario que aprobó la publicación y cuándo (UTC); null si nunca se aprobó */
    reviewed_by?: string | null;
    reviewed_at?: string | null;
}

/** Datos para crear o guardar un artículo desde el panel. */
export type BlogPostInput = Partial<BlogPost> & {
    /** Obligatorio para dejar el artículo publicado: confirma que una persona lo revisó */
    review_confirmed?: boolean;
};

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

/** Lo que falta hacer a mano en SICME con una cita de la web. */
export type SicmeAction = "registrar" | "mover" | "cancelar";

export interface Appointment {
    id: number;
    patient_name: string;
    service_name: string;
    doctor_id?: number | null;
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
    /** Solo si lo escrito al reservar no coincide con la ficha del paciente */
    booked_name?: string | null;
    record_phone?: string | null;
    contact_email?: string | null;
    contact_document?: string | null;
    sicme_action?: SicmeAction | null;
    /** Hora con la que quedó registrada en SICME; vacía si no está */
    sicme_start_time?: string | null;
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

/** Cómo recoge el consultorio la autorización (las de la web las da el propio paciente). */
export type StaffConsentChannel = "telefono" | "presencial";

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
    data_requests_open: number;
    data_requests_overdue: number;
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
    ranges: TimeRange[];
}

/** Franja de atención, "HH:MM". */
export interface TimeRange {
    start_time: string;
    end_time: string;
}

export interface DoctorSchedule {
    days: DaySchedule[];
    works_holidays: boolean;
}

/** Días completos sin atención. Sin médico = todo el consultorio. */
export interface ScheduleBlock {
    id: number;
    doctor_id: number | null;
    doctor_name: string | null;
    start_date: string;
    end_date: string;
    reason: string | null;
    /** Citas pendientes o confirmadas que ya había en esos días */
    active_appointments: number;
}

/** Por qué un día no tiene horas: festivo nacional o fecha bloqueada. */
export type ClosedReason = "festivo" | "bloqueo" | null;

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
        /** Lo que escribió quien reservó (vacío en citas anteriores a este registro) */
        booked_name: string | null;
        contact_phone: string | null;
        contact_email: string | null;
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
        channel_label: string;
        granted_at: string | null;
        revoked_at: string | null;
    }[];
    data_requests: {
        id: number;
        radicado: string;
        type: string;
        type_label: string;
        status: string;
        status_label: string;
        received_at: string;
        responded_at: string | null;
    }[];
}

// --- Solicitudes de los titulares (habeas data, fase C) ---

export interface DataRequestOptions {
    policy_version: string;
    types: { value: string; label: string; kind: "consulta" | "reclamo"; business_days: number; needs_description: boolean }[];
}

export interface DataRequestInput {
    type: string;
    requester_name: string;
    requester_document: string;
    acting_as: "titular" | "representante";
    on_behalf_of?: string;
    contact_channel: "email" | "phone";
    contact_value: string;
    description?: string;
    accept_policy: boolean;
}

export interface DataRequestReceipt {
    radicado: string;
    type_label: string;
    business_days: number;
    due_date: string;
    contact_channel: "email" | "phone";
}

export interface DataRequestItem {
    id: number;
    radicado: string;
    type: string;
    type_label: string;
    kind: "consulta" | "reclamo";
    status: string;
    status_label: string;
    requester_name: string;
    requester_document: string;
    acting_as: "titular" | "representante";
    on_behalf_of: string | null;
    contact_channel: "email" | "phone";
    contact_value: string;
    description: string | null;
    policy_version: string;
    patient: { id: number; name: string } | null;
    received_at: string;
    due_date: string;
    days_left: number | null;
    overdue: boolean;
    extended_at: string | null;
    extension_reason: string | null;
    can_extend: boolean;
    responded_at: string | null;
    response_summary: string | null;
    matching_patients?: { id: number; name: string; document_id: string; match: "titular" | "responsable" }[];
}

// --- Política de tratamiento (habeas data, fase A) ---

export type PolicyBlock = { type: "p"; text: string } | { type: "ul"; items: string[] };

export interface PrivacyPolicy {
    version: string;
    is_draft: boolean;
    effective_date: string | null;
    controller: { name: string; document: string; address: string; email: string; phone: string };
    missing: string[];
    sections: { id: string; title: string; blocks: PolicyBlock[] }[];
    content_hash: string;
}

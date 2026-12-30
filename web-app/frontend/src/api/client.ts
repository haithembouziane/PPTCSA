export interface BackendProvider {
  id: number;
  provider_id: string;
  source_id?: string | null;
  osm_url?: string | null;
  provider_name?: string | null;
  name_fr?: string | null;
  name_ar?: string | null;
  name_en?: string | null;
  operator?: string | null;
  provider_type?: string | null;
  specialty?: string | null;
  specialty_status?: string | null;
  phone?: string | null;
  phone_status?: string | null;
  wilaya?: string | null;
  wilaya_code?: string | null;
  commune?: string | null;
  address?: string | null;
  postcode?: string | null;
  opening_hours?: string | null;
  opening_hours_status?: string | null;
  latitude?: string | null;
  longitude?: string | null;
  website?: string | null;
  email?: string | null;
  services?: string | null;
  verification_status?: string | null;
  accepts_appointments?: string | null;
  online_booking?: boolean | null;
}

export interface SimulatedSlot {
  date: string;
  time: string;
  available: boolean;
  is_simulated: boolean;
}

export interface SimulatedAppointmentRequest {
  id: string;
  session_id: string;
  provider_id: number;
  provider_name?: string | null;
  provider_phone?: string | null;
  provider_address?: string | null;
  patient_name: string;
  patient_phone: string;
  requested_date: string;
  requested_time: string;
  notes?: string | null;
  status: "simulated_pending" | "cancelled";
  is_simulated: boolean;
  provider_confirmed: boolean;
  status_notice: string;
  created_at: string;
}

export interface FilterOptionsResponse {
  wilayas: Array<{ code: string | null; name: string }>;
  communes: string[];
  specialties: string[];
  types: string[];
}

export type TriageLanguage = "ar" | "dz" | "fr";

export interface TriageAnswer {
  symptom: string;
  value: "yes" | "no";
  language: TriageLanguage;
  text: string;
}

export interface SelfCareGuidance {
  id: string;
  title: string;
  advice: string[];
  seek_help: string[];
  sources: {
    id: string;
    organization: string;
    title: string;
    url: string;
    last_reviewed: string;
    sections: string[];
  }[];
}

export interface TriageTurnResponse {
  status: "question" | "complete" | "needs_review";
  language: TriageLanguage;
  symptom?: string | null;
  question?: string | null;
  outcome?: "Emergency" | "Consultation" | "Self-Care" | null;
  answers: TriageAnswer[];
  self_care_guidance: SelfCareGuidance[];
}

export async function requestTriageTurn(payload: {
  symptoms: string[];
  answers: TriageAnswer[];
  language: TriageLanguage;
}): Promise<TriageTurnResponse> {
  const sessionId = await ensurePatientSession();
  const res = await fetch("/api/triage/turn", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Session-ID": sessionId,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res
      .json()
      .catch(() => ({ detail: "Triage request failed" }));
    throw new Error(err.detail || "Triage request failed");
  }
  return res.json();
}

const SESSION_STORAGE_KEY = "seha_patient_session_id";

export async function ensurePatientSession(): Promise<string> {
  const existing = localStorage.getItem(SESSION_STORAGE_KEY);
  if (existing) {
    const check = await fetch("/api/appointments", {
      headers: { "X-Session-ID": existing },
    });
    if (check.ok) return existing;
  }

  const res = await fetch("/api/sessions", { method: "POST" });
  if (!res.ok) throw new Error("Unable to initialize patient session");
  const data = await res.json();
  localStorage.setItem(SESSION_STORAGE_KEY, data.session_id);
  return data.session_id;
}

export async function fetchFilterOptions(): Promise<FilterOptionsResponse> {
  const res = await fetch("/api/providers/filters");
  if (!res.ok) throw new Error("Failed to load filter metadata");
  return res.json();
}

export async function searchProviders(params: {
  q?: string;
  wilaya?: string;
  commune?: string;
  specialty?: string;
  provider_type?: string;
  has_phone?: boolean;
  limit?: number;
  offset?: number;
}): Promise<{ total: number; items: BackendProvider[] }> {
  const sp = new URLSearchParams();
  if (params.q) sp.set("q", params.q);
  if (params.wilaya) sp.set("wilaya", params.wilaya);
  if (params.commune) sp.set("commune", params.commune);
  if (params.specialty) sp.set("specialty", params.specialty);
  if (params.provider_type) sp.set("provider_type", params.provider_type);
  if (params.has_phone) sp.set("has_phone", "true");
  sp.set("limit", String(params.limit ?? 30));
  sp.set("offset", String(params.offset ?? 0));

  const res = await fetch(`/api/providers?${sp.toString()}`);
  if (!res.ok) throw new Error("Failed to search providers");
  return res.json();
}

export async function fetchProviderDetail(
  providerId: number,
): Promise<BackendProvider> {
  const res = await fetch(`/api/providers/${providerId}`);
  if (!res.ok) throw new Error("Failed to fetch provider details");
  return res.json();
}

export async function fetchProviderSimulatedSlots(
  providerId: number,
  date: string,
): Promise<{
  provider_id: number;
  date: string;
  disclaimer: string;
  slots: SimulatedSlot[];
}> {
  const res = await fetch(
    `/api/providers/${providerId}/slots?date=${encodeURIComponent(date)}`,
  );
  if (!res.ok) throw new Error("Failed to load simulated slots");
  return res.json();
}

export async function submitSimulatedAppointmentRequest(payload: {
  provider_id: number;
  patient_name: string;
  patient_phone: string;
  requested_date: string;
  requested_time: string;
  notes?: string;
}): Promise<SimulatedAppointmentRequest> {
  const sessionId = await ensurePatientSession();
  const res = await fetch("/api/appointments", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Session-ID": sessionId,
    },
    body: JSON.stringify({ ...payload, session_id: sessionId }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Request failed" }));
    throw new Error(err.detail || "Simulated appointment request failed");
  }
  return res.json();
}

export async function fetchSessionAppointmentRequests(): Promise<
  SimulatedAppointmentRequest[]
> {
  const sessionId = await ensurePatientSession();
  const res = await fetch("/api/appointments", {
    headers: { "X-Session-ID": sessionId },
  });
  if (!res.ok) throw new Error("Failed to fetch appointment request history");
  return res.json();
}

export async function fetchAppointmentRequestDetail(
  requestId: string,
): Promise<SimulatedAppointmentRequest> {
  const sessionId = await ensurePatientSession();
  const res = await fetch(
    `/api/appointments/${encodeURIComponent(requestId)}`,
    {
      headers: { "X-Session-ID": sessionId },
    },
  );
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Access denied" }));
    throw new Error(err.detail || "Unable to load request details");
  }
  return res.json();
}

export async function cancelSessionAppointmentRequest(
  requestId: string,
): Promise<SimulatedAppointmentRequest> {
  const sessionId = await ensurePatientSession();
  const res = await fetch(
    `/api/appointments/${encodeURIComponent(requestId)}`,
    {
      method: "DELETE",
      headers: { "X-Session-ID": sessionId },
    },
  );
  if (!res.ok) {
    const err = await res
      .json()
      .catch(() => ({ detail: "Cancellation failed" }));
    throw new Error(err.detail || "Cancellation failed");
  }
  return res.json();
}

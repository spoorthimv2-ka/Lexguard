// lib/api.ts — Typed fetch client for LexGuard backend

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("lexguard_token");
}

async function request<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (!headers["Content-Type"] && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }

  const controller = new AbortController();
  const timeoutMs = options.body instanceof FormData ? 30000 : 5000;
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
      signal: options.signal ?? controller.signal,
    });
  } catch (err: unknown) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(408, "Request timed out. Please check the backend connection.");
    }
    throw err;
  } finally {
    clearTimeout(timeoutId);
  }

  if (res.status === 401) throw new ApiError(401, "Unauthorized — please sign in.");
  if (res.status === 403) throw new ApiError(403, "Forbidden — access denied.");
  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    throw new ApiError(res.status, detail?.detail ?? "Request failed.");
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = "ApiError";
  }
}

// ── Types ──────────────────────────────────────────────────

export type RiskLevel = "low" | "medium" | "high";

export interface Organization {
  id: string;
  name: string;
  slug: string;
  logo_url: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface User {
  id: string;
  org_id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  avatar_url: string | null;
  created_at: string;
}

export interface Document {
  id: string;
  org_id: string;
  user_id: string;
  title: string;
  description: string | null;
  file_url: string | null;
  file_type: string | null;
  file_size_bytes: number | null;
  status: "pending" | "queued" | "processing" | "completed" | "failed" | "archived";
  page_count: number | null;
  language: string;
  overall_risk_score: number | null;
  created_at: string;
  updated_at: string;
}

export interface Clause {
  id: string;
  org_id: string;
  document_id: string;
  title: string;
  text: string;
  clause_type: string;
  risk_level: RiskLevel;
  risk_score: number;
  risk_rationale: string | null;
  summary: string | null;
  suggestion: string | null;
  position: number;
  page_number: number | null;
  created_at: string;
}

export interface DocumentAnalysis {
  document: Document;
  clauses: Clause[];
  total_clauses: number;
  risk_summary: { low: number; medium: number; high: number; critical: number };
}

export interface UploadResponse {
  document_id: string;
  status: string;
  message: string;
  file_name: string;
  file_size_bytes: number;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  cited_clauses?: string[];
}

// ── API calls ─────────────────────────────────────────────

export const api = {
  // ── Organization ───────────────────────────────────────
  getMyOrg(): Promise<Organization> {
    return request<Organization>("/api/v1/organizations/me");
  },

  // ── Users ──────────────────────────────────────────────
  getMe(): Promise<User> {
    return request<User>("/api/v1/users/me");
  },

  listUsers(): Promise<User[]> {
    return request<User[]>("/api/v1/users/");
  },

  // ── Documents ──────────────────────────────────────────
  listDocuments(): Promise<Document[]> {
    return request<Document[]>("/api/v1/documents/");
  },

  uploadDocument(file: File): Promise<UploadResponse> {
    const form = new FormData();
    form.append("file", file);
    return request<UploadResponse>("/api/v1/documents/upload", {
      method: "POST",
      body: form,
    });
  },

  getDocumentAnalysis(id: string): Promise<DocumentAnalysis> {
    return request<DocumentAnalysis>(`/api/v1/documents/${id}/analysis`);
  },

  getDocument(id: string): Promise<Document> {
    return request<Document>(`/api/v1/documents/${id}`);
  },

  deleteDocument(id: string): Promise<void> {
    return request<void>(`/api/v1/documents/${id}`, { method: "DELETE" });
  },

  // ── Clauses ────────────────────────────────────────────
  listClauses(documentId?: string): Promise<Clause[]> {
    const qs = documentId ? `?document_id=${documentId}` : "";
    return request<Clause[]>(`/api/v1/clauses/${qs}`);
  },

  // ── Chat ───────────────────────────────────────────────
  sendChat(documentId: string, messages: ChatMessage[]): Promise<ChatMessage> {
    return request<ChatMessage>(`/api/v1/documents/${documentId}/chat`, {
      method: "POST",
      body: JSON.stringify({ messages }),
    });
  },
};

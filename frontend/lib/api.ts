export type Role = "admin" | "editeur" | "lecteur";

export interface Session {
  token: string;
  email: string;
  role: Role;
}

export interface SearchResult {
  passage_id: number;
  document_id: number;
  titre: string;
  extrait: string;
  langue: string | null;
  type_fichier: string;
  categorie: string | null;
  source: string;
  url: string | null;
  lien: string;
  score: number;
  rang_semantique: number | null;
  rang_lexical: number | null;
  score_rerank: number | null;
}

export interface SearchResponse {
  requete_id: number;
  query: string;
  langue_detectee: string | null;
  mode: string;
  latence_ms: number;
  correction: string | null;
  resultats: SearchResult[];
  facettes: Record<string, Record<string, number>>;
}

export interface DocumentInfo {
  id: number;
  titre: string;
  source: string;
  url: string | null;
  type_fichier: string;
  langue: string | null;
  categorie: string | null;
  statut: string;
  erreur: string | null;
  nb_passages: number;
  collection_id: number;
  cree_le: string;
}

export interface CollectionInfo {
  id: number;
  nom: string;
  description: string | null;
  publique: boolean;
  nb_documents: number;
}

export interface UserInfo {
  id: number;
  email: string;
  role: Role;
  actif: boolean;
}

const KEY = "p23.session";

export function getSession(): Session | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

export function setSession(s: Session | null) {
  try {
    if (s) window.localStorage.setItem(KEY, JSON.stringify(s));
    else window.localStorage.removeItem(KEY);
  } catch {
    /* stockage indisponible */
  }
  window.dispatchEvent(new Event("p23-session"));
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const s = getSession();
  const headers = new Headers(init.headers);
  if (s) headers.set("Authorization", `Bearer ${s.token}`);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const res = await fetch(path, { ...init, headers });
  if (res.status === 401 && s) {
    setSession(null);
    if (typeof window !== "undefined") window.location.href = "/login";
  }
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const body = await res.json();
      msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      /* corps non JSON */
    }
    throw new ApiError(res.status, msg);
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

/** Ouvre le document source : URL d'origine, ou téléchargement authentifié du fichier stocké. */
export async function openDocument(r: { url: string | null; lien: string }) {
  if (r.url) {
    window.open(r.url, "_blank", "noopener");
    return;
  }
  const s = getSession();
  const res = await fetch(r.lien, { headers: s ? { Authorization: `Bearer ${s.token}` } : {} });
  if (!res.ok) throw new ApiError(res.status, res.statusText);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  window.open(url, "_blank", "noopener");
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

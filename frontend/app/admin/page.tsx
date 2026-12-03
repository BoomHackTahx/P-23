"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, getSession, type CollectionInfo, type DocumentInfo, type Role, type Session, type UserInfo } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

type Tab = "documents" | "collections" | "users" | "apiKeys" | "stats";

export default function AdminPage() {
  const { t } = useI18n();
  const router = useRouter();
  const [session, setSession] = useState<Session | null>(null);
  const [tab, setTab] = useState<Tab>("documents");

  useEffect(() => {
    const s = getSession();
    if (!s) router.replace("/login");
    else if (s.role === "lecteur") router.replace("/");
    else setSession(s);
  }, [router]);

  if (!session) return null;
  const isAdmin = session.role === "admin";
  const tabs: Tab[] = isAdmin ? ["documents", "collections", "users", "apiKeys", "stats"] : ["documents", "collections", "apiKeys"];

  return (
    <>
      <h1>{t("admin")}</h1>
      <div className="tabs" role="tablist">
        {tabs.map((k) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}>
            {t(k)}
          </button>
        ))}
      </div>
      {tab === "documents" && <Documents isAdmin={isAdmin} />}
      {tab === "collections" && <Collections />}
      {tab === "users" && <Users />}
      {tab === "apiKeys" && <ApiKeys />}
      {tab === "stats" && <Stats />}
    </>
  );
}

function useCollections() {
  const [cols, setCols] = useState<CollectionInfo[]>([]);
  const load = useCallback(() => api<CollectionInfo[]>("/api/v1/collections").then(setCols).catch(() => {}), []);
  useEffect(() => {
    load();
  }, [load]);
  return { cols, load };
}

function Documents({ isAdmin }: { isAdmin: boolean }) {
  const { t } = useI18n();
  const { cols } = useCollections();
  const [docs, setDocs] = useState<DocumentInfo[]>([]);
  const [colId, setColId] = useState("");
  const [category, setCategory] = useState("");
  const [url, setUrl] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    const qs = colId ? `?collection_id=${colId}&limit=200` : "?limit=200";
    api<DocumentInfo[]>(`/api/v1/documents${qs}`).then(setDocs).catch((e) => setMsg(e.message));
  }, [colId]);

  useEffect(() => {
    load();
    // rafraîchit tant que des documents sont en cours d'indexation
    const id = setInterval(load, 4000);
    return () => clearInterval(id);
  }, [load]);

  async function upload(files: FileList | null) {
    if (!files?.length) return;
    setBusy(true);
    setMsg(null);
    let ok = 0;
    for (const f of Array.from(files)) {
      const fd = new FormData();
      fd.append("file", f);
      if (colId) fd.append("collection_id", colId);
      if (category) fd.append("categorie", category);
      try {
        await api("/api/v1/documents", { method: "POST", body: fd });
        ok++;
      } catch (e) {
        setMsg(`${f.name} : ${(e as Error).message}`);
      }
    }
    setBusy(false);
    if (ok) load();
  }

  async function importUrl(e: FormEvent) {
    e.preventDefault();
    setMsg(null);
    try {
      await api("/api/v1/documents/url", {
        method: "POST",
        body: JSON.stringify({ url, collection_id: colId ? Number(colId) : null, categorie: category || null }),
      });
      setUrl("");
      load();
    } catch (err) {
      setMsg((err as Error).message);
    }
  }

  async function reindex(body: object) {
    const r = await api<{ documents_en_file: number }>("/api/v1/reindex", { method: "POST", body: JSON.stringify(body) });
    setMsg(`${r.documents_en_file} document(s) → ${t("reindex")}`);
    load();
  }

  async function remove(id: number) {
    if (!confirm(t("confirmDelete"))) return;
    await api(`/api/v1/documents/${id}`, { method: "DELETE" }).catch((e) => setMsg(e.message));
    load();
  }

  return (
    <>
      <div className="card" style={{ display: "grid", gap: 12 }}>
        <div className="row">
          <select value={colId} onChange={(e) => setColId(e.target.value)} aria-label={t("collection")}>
            <option value="">{t("allCollections")} (upload → general)</option>
            {cols.map((c) => (
              <option key={c.id} value={c.id}>{c.nom}</option>
            ))}
          </select>
          <input placeholder={t("category")} value={category} onChange={(e) => setCategory(e.target.value)} />
          <label className="row">
            <span>{t("upload")} :</span>
            <input type="file" multiple disabled={busy} accept=".pdf,.docx,.txt,.html,.htm,.md,.csv" onChange={(e) => { upload(e.target.files); e.target.value = ""; }} />
          </label>
        </div>
        <form className="row" onSubmit={importUrl}>
          <input className="grow" type="url" placeholder="https://…" value={url} onChange={(e) => setUrl(e.target.value)} required />
          <button type="submit">{t("importUrl")}</button>
        </form>
        {isAdmin && (
          <div className="row">
            <button className="secondary" onClick={() => reindex(colId ? { collection_id: Number(colId) } : {})}>{t("reindex")}</button>
            <button className="secondary" onClick={() => reindex({ only_errors: true })}>{t("reindexErrors")}</button>
          </div>
        )}
        {msg && <p className="muted">{msg}</p>}
      </div>

      <h2>{t("documents")} ({docs.length})</h2>
      <div style={{ overflowX: "auto" }}>
        <table>
          <thead>
            <tr><th>ID</th><th>Titre</th><th>Type</th><th>Langue</th><th>{t("category")}</th><th>{t("status")}</th><th>{t("passages")}</th><th /></tr>
          </thead>
          <tbody>
            {docs.map((d) => (
              <tr key={d.id}>
                <td>{d.id}</td>
                <td>{d.titre}</td>
                <td>{d.type_fichier}</td>
                <td>{d.langue ?? "—"}</td>
                <td>{d.categorie ?? "—"}</td>
                <td className={`status-${d.statut}`} title={d.erreur ?? ""}>{d.statut}</td>
                <td>{d.nb_passages}</td>
                <td><button className="danger" onClick={() => remove(d.id)}>{t("delete")}</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

function Collections() {
  const { t } = useI18n();
  const { cols, load } = useCollections();
  const [nom, setNom] = useState("");
  const [description, setDescription] = useState("");
  const [publique, setPublique] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  async function create(e: FormEvent) {
    e.preventDefault();
    try {
      await api("/api/v1/collections", { method: "POST", body: JSON.stringify({ nom, description, publique }) });
      setNom("");
      setDescription("");
      load();
    } catch (err) {
      setMsg((err as Error).message);
    }
  }

  async function togglePublic(c: CollectionInfo) {
    await api(`/api/v1/collections/${c.id}`, { method: "PATCH", body: JSON.stringify({ nom: c.nom, description: c.description, publique: !c.publique }) }).catch((e) => setMsg(e.message));
    load();
  }

  async function remove(c: CollectionInfo) {
    if (!confirm(`${t("confirmDelete")} (${c.nb_documents} documents)`)) return;
    await api(`/api/v1/collections/${c.id}`, { method: "DELETE" }).catch((e) => setMsg(e.message));
    load();
  }

  return (
    <>
      <form className="card row" onSubmit={create}>
        <input placeholder={t("name")} value={nom} onChange={(e) => setNom(e.target.value)} required />
        <input className="grow" placeholder="Description" value={description} onChange={(e) => setDescription(e.target.value)} />
        <label className="row"><input type="checkbox" checked={publique} onChange={(e) => setPublique(e.target.checked)} /> {t("public")}</label>
        <button type="submit">{t("create")}</button>
      </form>
      {msg && <p className="error">{msg}</p>}
      <table style={{ marginTop: 16 }}>
        <thead><tr><th>{t("name")}</th><th>Description</th><th>{t("public")}</th><th>{t("documents")}</th><th /></tr></thead>
        <tbody>
          {cols.map((c) => (
            <tr key={c.id}>
              <td>{c.nom}</td>
              <td>{c.description}</td>
              <td><input type="checkbox" checked={c.publique} onChange={() => togglePublic(c)} aria-label={t("public")} /></td>
              <td>{c.nb_documents}</td>
              <td><button className="danger" onClick={() => remove(c)}>{t("delete")}</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

function Users() {
  const { t } = useI18n();
  const [users, setUsers] = useState<UserInfo[]>([]);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Role>("lecteur");
  const [msg, setMsg] = useState<string | null>(null);
  const load = useCallback(() => api<UserInfo[]>("/api/v1/users").then(setUsers).catch((e) => setMsg(e.message)), []);
  useEffect(() => {
    load();
  }, [load]);

  async function create(e: FormEvent) {
    e.preventDefault();
    try {
      await api("/api/v1/users", { method: "POST", body: JSON.stringify({ email, password, role }) });
      setEmail("");
      setPassword("");
      load();
    } catch (err) {
      setMsg((err as Error).message);
    }
  }

  const patch = (id: number, body: object) =>
    api(`/api/v1/users/${id}`, { method: "PATCH", body: JSON.stringify(body) }).then(load).catch((e) => setMsg(e.message));

  return (
    <>
      <form className="card row" onSubmit={create}>
        <input type="email" placeholder={t("email")} value={email} onChange={(e) => setEmail(e.target.value)} required />
        <input type="password" placeholder={t("password")} minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} required />
        <select value={role} onChange={(e) => setRole(e.target.value as Role)}>
          <option value="lecteur">lecteur</option>
          <option value="editeur">editeur</option>
          <option value="admin">admin</option>
        </select>
        <button type="submit">{t("create")}</button>
      </form>
      {msg && <p className="error">{msg}</p>}
      <table style={{ marginTop: 16 }}>
        <thead><tr><th>ID</th><th>{t("email")}</th><th>{t("role")}</th><th>Actif</th><th /></tr></thead>
        <tbody>
          {users.map((u) => (
            <tr key={u.id}>
              <td>{u.id}</td>
              <td>{u.email}</td>
              <td>
                <select value={u.role} onChange={(e) => patch(u.id, { role: e.target.value })}>
                  <option value="lecteur">lecteur</option>
                  <option value="editeur">editeur</option>
                  <option value="admin">admin</option>
                </select>
              </td>
              <td><input type="checkbox" checked={u.actif} onChange={() => patch(u.id, { actif: !u.actif })} /></td>
              <td>
                <button className="danger" onClick={() => confirm(t("confirmDelete")) && api(`/api/v1/users/${u.id}`, { method: "DELETE" }).then(load).catch((e) => setMsg(e.message))}>
                  {t("delete")}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

interface ApiKey { id: number; nom: string; prefixe: string; quota: number; revoquee: boolean; cree_le: string }

function ApiKeys() {
  const { t } = useI18n();
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [nom, setNom] = useState("");
  const [created, setCreated] = useState<string | null>(null);
  const load = useCallback(() => api<ApiKey[]>("/api/v1/api-keys").then(setKeys).catch(() => {}), []);
  useEffect(() => {
    load();
  }, [load]);

  async function create(e: FormEvent) {
    e.preventDefault();
    const r = await api<{ cle: string }>("/api/v1/api-keys", { method: "POST", body: JSON.stringify({ nom }) });
    setCreated(r.cle);
    setNom("");
    load();
  }

  return (
    <>
      <form className="card row" onSubmit={create}>
        <input className="grow" placeholder={t("name")} value={nom} onChange={(e) => setNom(e.target.value)} required />
        <button type="submit">{t("create")}</button>
      </form>
      {created && (
        <p className="card">
          {t("newKey")} <code>{created}</code>
        </p>
      )}
      <table style={{ marginTop: 16 }}>
        <thead><tr><th>{t("name")}</th><th>Préfixe</th><th>Quota / jour</th><th>{t("status")}</th><th /></tr></thead>
        <tbody>
          {keys.map((k) => (
            <tr key={k.id}>
              <td>{k.nom}</td>
              <td><code>{k.prefixe}…</code></td>
              <td>{k.quota}</td>
              <td>{k.revoquee ? "révoquée" : "active"}</td>
              <td>{!k.revoquee && <button className="danger" onClick={() => api(`/api/v1/api-keys/${k.id}`, { method: "DELETE" }).then(load)}>Révoquer</button>}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted">Usage : <code>curl -H &quot;X-API-Key: p23_…&quot; -d &apos;{`{"query":"..."}`}&apos; -H &quot;Content-Type: application/json&quot; /api/v1/search</code></p>
    </>
  );
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type StatsData = any;

function Stats() {
  const { t } = useI18n();
  const [days, setDays] = useState(30);
  const [s, setS] = useState<StatsData | null>(null);
  useEffect(() => {
    api<StatsData>(`/api/v1/stats?days=${days}`).then(setS).catch(() => {});
  }, [days]);
  if (!s) return null;
  const maxDay = Math.max(1, ...s.requetes.par_jour.map((d: { n: number }) => d.n));

  return (
    <>
      <div className="row" style={{ marginBottom: 12 }}>
        <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
          {[7, 30, 90, 365].map((d) => (
            <option key={d} value={d}>{d} jours</option>
          ))}
        </select>
      </div>
      <div className="kpis">
        <Kpi v={s.index.documents} l={t("documents")} />
        <Kpi v={s.index.passages} l={t("passages")} />
        <Kpi v={s.requetes.total} l={t("queries")} />
        <Kpi v={`${s.requetes.latence_p95_ms} ms`} l={`${t("latency")} p95`} />
        <Kpi v={`${(s.requetes.taux_sans_resultat * 100).toFixed(1)} %`} l={t("zeroResults")} />
        <Kpi v={`${s.feedback.positifs} / ${s.feedback.negatifs}`} l={`${t("feedback")} 👍 / 👎`} />
      </div>

      <h2>{t("queries")} / jour</h2>
      <div className="card" style={{ display: "flex", alignItems: "flex-end", gap: 3, height: 140 }}>
        {s.requetes.par_jour.map((d: { date: string; n: number }) => (
          <div key={d.date} title={`${d.date} : ${d.n}`} style={{ flex: 1, background: "var(--accent)", height: `${(d.n / maxDay) * 100}%`, minHeight: 2, borderRadius: 2 }} />
        ))}
      </div>

      <div className="layout" style={{ gridTemplateColumns: "1fr 1fr" }}>
        <QueryTable title={t("frequent")} rows={s.requetes.frequentes} />
        <QueryTable title={t("zeroResults")} rows={s.requetes.frequentes_sans_resultat} />
      </div>
    </>
  );
}

function Kpi({ v, l }: { v: string | number; l: string }) {
  return (
    <div className="card kpi">
      <div className="v">{v}</div>
      <div className="l">{l}</div>
    </div>
  );
}

function QueryTable({ title, rows }: { title: string; rows: { texte: string; n: number }[] }) {
  return (
    <div>
      <h2>{title}</h2>
      <table>
        <tbody>
          {rows.map((r) => (
            <tr key={r.texte}><td dir="auto">{r.texte}</td><td style={{ textAlign: "end" }}>{r.n}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { api, setSession, type Role } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export default function LoginPage() {
  const { t } = useI18n();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api<{ access_token: string; role: Role; email: string }>("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setSession({ token: r.access_token, role: r.role, email: r.email });
      router.push("/");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card login" onSubmit={submit}>
      <h1>{t("login")}</h1>
      <label>
        {t("email")}
        <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} style={{ width: "100%" }} autoComplete="username" />
      </label>
      <label>
        {t("password")}
        <input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} style={{ width: "100%" }} autoComplete="current-password" />
      </label>
      {error && <p className="error" role="alert">{error}</p>}
      <button type="submit" disabled={busy}>{t("login")}</button>
    </form>
  );
}

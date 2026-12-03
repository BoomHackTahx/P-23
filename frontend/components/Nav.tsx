"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { getSession, setSession, type Session } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export default function Nav() {
  const { t, lang, setLang } = useI18n();
  const router = useRouter();
  const [session, setS] = useState<Session | null>(null);

  useEffect(() => {
    const sync = () => setS(getSession());
    sync();
    window.addEventListener("p23-session", sync);
    return () => window.removeEventListener("p23-session", sync);
  }, []);

  return (
    <header className="nav">
      <Link href="/" className="brand">
        P23 <span>· recherche sémantique</span>
      </Link>
      <nav>
        {session && (session.role === "admin" || session.role === "editeur") && <Link href="/admin">{t("admin")}</Link>}
        <button className="link" onClick={() => setLang(lang === "fr" ? "en" : "fr")} aria-label="Langue">
          {lang === "fr" ? "EN" : "FR"}
        </button>
        {session ? (
          <>
            <span className="muted">{session.email}</span>
            <button
              className="link"
              onClick={() => {
                setSession(null);
                router.push("/login");
              }}
            >
              {t("logout")}
            </button>
          </>
        ) : (
          <Link href="/login">{t("login")}</Link>
        )}
      </nav>
    </header>
  );
}

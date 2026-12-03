"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

const dict = {
  fr: {
    search: "Rechercher",
    placeholder: "Posez votre question, dans la langue de votre choix…",
    mode: "Mode",
    hybrid: "Hybride",
    semantic: "Sémantique",
    lexical: "Lexical",
    rerank: "Reclassement",
    languages: "Langues",
    category: "Catégorie",
    fileType: "Type de fichier",
    source: "Source",
    from: "Du",
    to: "Au",
    results: "résultats",
    noResults: "Aucun résultat.",
    didYouMean: "Essayez avec :",
    detected: "Langue détectée",
    open: "Ouvrir",
    useful: "Pertinent",
    notUseful: "Non pertinent",
    thanks: "Merci !",
    login: "Connexion",
    logout: "Déconnexion",
    email: "Email",
    password: "Mot de passe",
    admin: "Administration",
    documents: "Documents",
    collections: "Collections",
    users: "Utilisateurs",
    stats: "Statistiques",
    apiKeys: "Clés d'API",
    upload: "Importer",
    importUrl: "Importer une URL",
    reindex: "Réindexer",
    reindexErrors: "Réindexer les erreurs",
    delete: "Supprimer",
    create: "Créer",
    name: "Nom",
    public: "Publique",
    role: "Rôle",
    status: "Statut",
    passages: "Passages",
    refresh: "Actualiser",
    allCollections: "Toutes les collections",
    collection: "Collection",
    frequent: "Requêtes fréquentes",
    zeroResults: "Requêtes sans résultat",
    latency: "Latence",
    queries: "Requêtes",
    feedback: "Retours",
    newKey: "Nouvelle clé (copiez-la, elle ne sera plus affichée) :",
    confirmDelete: "Confirmer la suppression ?",
  },
  en: {
    search: "Search",
    placeholder: "Ask your question, in any language…",
    mode: "Mode",
    hybrid: "Hybrid",
    semantic: "Semantic",
    lexical: "Lexical",
    rerank: "Reranking",
    languages: "Languages",
    category: "Category",
    fileType: "File type",
    source: "Source",
    from: "From",
    to: "To",
    results: "results",
    noResults: "No results.",
    didYouMean: "Try:",
    detected: "Detected language",
    open: "Open",
    useful: "Relevant",
    notUseful: "Not relevant",
    thanks: "Thanks!",
    login: "Sign in",
    logout: "Sign out",
    email: "Email",
    password: "Password",
    admin: "Administration",
    documents: "Documents",
    collections: "Collections",
    users: "Users",
    stats: "Statistics",
    apiKeys: "API keys",
    upload: "Upload",
    importUrl: "Import a URL",
    reindex: "Reindex",
    reindexErrors: "Reindex failed",
    delete: "Delete",
    create: "Create",
    name: "Name",
    public: "Public",
    role: "Role",
    status: "Status",
    passages: "Passages",
    refresh: "Refresh",
    allCollections: "All collections",
    collection: "Collection",
    frequent: "Frequent queries",
    zeroResults: "Zero-result queries",
    latency: "Latency",
    queries: "Queries",
    feedback: "Feedback",
    newKey: "New key (copy it now, it won't be shown again):",
    confirmDelete: "Confirm deletion?",
  },
} as const;

export type Lang = keyof typeof dict;
type Key = keyof (typeof dict)["fr"];

const Ctx = createContext<{ lang: Lang; setLang: (l: Lang) => void; t: (k: Key) => string }>({
  lang: "fr",
  setLang: () => {},
  t: (k) => dict.fr[k],
});

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>("fr");
  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("p23.lang");
      if (saved === "fr" || saved === "en") setLangState(saved);
    } catch {
      /* ignore */
    }
  }, []);
  const setLang = (l: Lang) => {
    setLangState(l);
    try {
      window.localStorage.setItem("p23.lang", l);
    } catch {
      /* ignore */
    }
    document.documentElement.lang = l;
  };
  return <Ctx.Provider value={{ lang, setLang, t: (k) => dict[lang][k] }}>{children}</Ctx.Provider>;
}

export const useI18n = () => useContext(Ctx);

export const LANG_LABELS: Record<string, string> = {
  fr: "Français",
  en: "English",
  mg: "Malagasy",
  es: "Español",
  ar: "العربية",
};

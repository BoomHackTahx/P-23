"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, getSession, openDocument, type CollectionInfo, type SearchResponse } from "@/lib/api";
import { LANG_LABELS, useI18n } from "@/lib/i18n";

type Mode = "hybrid" | "semantic" | "lexical";

export default function SearchPage() {
  const { t } = useI18n();
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<Mode>("hybrid");
  const [rerank, setRerank] = useState(false);
  const [langs, setLangs] = useState<string[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [types, setTypes] = useState<string[]>([]);
  const [collectionId, setCollectionId] = useState<string>("");
  const [dateMin, setDateMin] = useState("");
  const [dateMax, setDateMax] = useState("");
  const [collections, setCollections] = useState<CollectionInfo[]>([]);
  const [data, setData] = useState<SearchResponse | null>(null);
  const [suggest, setSuggest] = useState<string[]>([]);
  const [voted, setVoted] = useState<Record<number, number>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => {
    if (!getSession()) router.replace("/login");
    else api<CollectionInfo[]>("/api/v1/collections").then(setCollections).catch(() => {});
  }, [router]);

  async function run(q = query) {
    if (!q.trim()) return;
    setBusy(true);
    setError(null);
    setSuggest([]);
    try {
      const r = await api<SearchResponse>("/api/v1/search", {
        method: "POST",
        body: JSON.stringify({
          query: q,
          mode,
          rerank: rerank || null,
          top_k: 10,
          filters: {
            langues: langs.length ? langs : null,
            categories: categories.length ? categories : null,
            types_fichier: types.length ? types : null,
            collection_ids: collectionId ? [Number(collectionId)] : null,
            date_min: dateMin ? `${dateMin}T00:00:00Z` : null,
            date_max: dateMax ? `${dateMax}T23:59:59Z` : null,
          },
        }),
      });
      setData(r);
      setVoted({});
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  // relance automatique quand un filtre change
  useEffect(() => {
    if (data) run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode, rerank, langs, categories, types, collectionId, dateMin, dateMax]);

  function onType(v: string) {
    setQuery(v);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      if (v.trim().length >= 2) api<string[]>(`/api/v1/suggest?q=${encodeURIComponent(v)}`).then(setSuggest).catch(() => {});
      else setSuggest([]);
    }, 250);
  }

  async function vote(passageId: number, note: 1 | -1) {
    if (!data) return;
    await api("/api/v1/feedback", { method: "POST", body: JSON.stringify({ requete_id: data.requete_id, passage_id: passageId, note }) });
    setVoted((v) => ({ ...v, [passageId]: note }));
  }

  const toggle = (list: string[], set: (v: string[]) => void, v: string) =>
    set(list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);

  const facet = (name: string) => Object.entries(data?.facettes?.[name] ?? {});

  return (
    <>
      <form
        className="searchbar"
        role="search"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          run();
        }}
      >
        <input
          aria-label={t("search")}
          list="suggestions"
          value={query}
          placeholder={t("placeholder")}
          onChange={(e) => onType(e.target.value)}
          autoFocus
        />
        <datalist id="suggestions">
          {suggest.map((s) => (
            <option key={s} value={s} />
          ))}
        </datalist>
        <button type="submit" disabled={busy}>{t("search")}</button>
      </form>

      <div className="layout">
        <aside className="filters">
          <fieldset>
            <legend>{t("mode")}</legend>
            {(["hybrid", "semantic", "lexical"] as Mode[]).map((m) => (
              <label key={m}>
                <input type="radio" name="mode" checked={mode === m} onChange={() => setMode(m)} /> {t(m)}
              </label>
            ))}
            <label>
              <input type="checkbox" checked={rerank} onChange={(e) => setRerank(e.target.checked)} /> {t("rerank")}
            </label>
          </fieldset>

          <fieldset>
            <legend>{t("languages")}</legend>
            {Object.entries(LANG_LABELS).map(([code, label]) => (
              <label key={code}>
                <input type="checkbox" checked={langs.includes(code)} onChange={() => toggle(langs, setLangs, code)} />
                {label}
                {data?.facettes?.langue?.[code] ? <span className="muted">({data.facettes.langue[code]})</span> : null}
              </label>
            ))}
          </fieldset>

          {collections.length > 1 && (
            <fieldset>
              <legend>{t("collection")}</legend>
              <select value={collectionId} onChange={(e) => setCollectionId(e.target.value)}>
                <option value="">{t("allCollections")}</option>
                {collections.map((c) => (
                  <option key={c.id} value={c.id}>{c.nom}</option>
                ))}
              </select>
            </fieldset>
          )}

          {(facet("categorie").length > 0 || categories.length > 0) && (
            <fieldset>
              <legend>{t("category")}</legend>
              {Array.from(new Set([...facet("categorie").map(([k]) => k), ...categories])).map((c) => (
                <label key={c}>
                  <input type="checkbox" checked={categories.includes(c)} onChange={() => toggle(categories, setCategories, c)} />
                  {c} <span className="muted">({data?.facettes?.categorie?.[c] ?? 0})</span>
                </label>
              ))}
            </fieldset>
          )}

          {(facet("type_fichier").length > 0 || types.length > 0) && (
            <fieldset>
              <legend>{t("fileType")}</legend>
              {Array.from(new Set([...facet("type_fichier").map(([k]) => k), ...types])).map((c) => (
                <label key={c}>
                  <input type="checkbox" checked={types.includes(c)} onChange={() => toggle(types, setTypes, c)} />
                  {c.toUpperCase()} <span className="muted">({data?.facettes?.type_fichier?.[c] ?? 0})</span>
                </label>
              ))}
            </fieldset>
          )}

          <fieldset>
            <legend>Date</legend>
            <label>{t("from")} <input type="date" value={dateMin} onChange={(e) => setDateMin(e.target.value)} /></label>
            <label>{t("to")} <input type="date" value={dateMax} onChange={(e) => setDateMax(e.target.value)} /></label>
          </fieldset>
        </aside>

        <section aria-live="polite">
          {error && <p className="error">{error}</p>}
          {data && (
            <p className="muted">
              {data.resultats.length} {t("results")} · {data.latence_ms} ms
              {data.langue_detectee && <> · {t("detected")} : {LANG_LABELS[data.langue_detectee] ?? data.langue_detectee}</>}
            </p>
          )}
          {data?.correction && (
            <p>
              {t("didYouMean")}{" "}
              <button className="link" onClick={() => { setQuery(data.correction!); run(data.correction!); }}>
                {data.correction}
              </button>
            </p>
          )}
          {data && data.resultats.length === 0 && <p>{t("noResults")}</p>}

          {data?.resultats.map((r) => (
            <article key={r.passage_id} className="result">
              <h3>
                <button className="link" onClick={() => openDocument(r).catch((e) => setError(e.message))}>{r.titre}</button>
              </h3>
              <div className="tags">
                {r.langue && <span className="tag">{LANG_LABELS[r.langue] ?? r.langue}</span>}
                <span className="tag">{r.type_fichier.toUpperCase()}</span>
                {r.categorie && <span className="tag">{r.categorie}</span>}
                <span className="muted" title="rangs sémantique / lexical">
                  score {r.score.toFixed(4)}
                  {r.rang_semantique ? ` · sém #${r.rang_semantique}` : ""}
                  {r.rang_lexical ? ` · lex #${r.rang_lexical}` : ""}
                </span>
              </div>
              {/* extrait échappé côté serveur, seuls les <mark> sont ajoutés */}
              <p dir="auto" dangerouslySetInnerHTML={{ __html: r.extrait }} />
              <div className="row">
                {voted[r.passage_id] ? (
                  <span className="muted">{t("thanks")}</span>
                ) : (
                  <>
                    <button className="secondary" onClick={() => vote(r.passage_id, 1)} aria-label={t("useful")}>👍</button>
                    <button className="secondary" onClick={() => vote(r.passage_id, -1)} aria-label={t("notUseful")}>👎</button>
                  </>
                )}
              </div>
            </article>
          ))}
        </section>
      </div>
    </>
  );
}

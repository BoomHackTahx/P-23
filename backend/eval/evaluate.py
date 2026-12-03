"""Évaluation de la qualité de recherche via l'API.

Jeu d'évaluation (JSONL), une requête par ligne :
  {"query": "...", "lang": "fr", "relevant_titles": ["..."], "cross_lingual": true}

Usage :
  python -m eval.evaluate --api http://localhost:8000 --dataset eval/dataset.sample.jsonl \
      --email admin@p23.local --password admin1234 --modes semantic lexical hybrid
"""
import argparse
import json
import statistics
import time

import httpx

from eval.metrics import mrr, ndcg_at_k, recall_at_k

TARGETS = {"recall@10": 0.85, "mrr": 0.70, "ndcg@10": 0.75}


def run(api: str, dataset: str, email: str, password: str, modes: list[str], rerank: bool | None) -> dict:
    client = httpx.Client(base_url=api, timeout=30)
    token = client.post("/api/v1/auth/login", json={"email": email, "password": password}).json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    rows = [json.loads(line) for line in open(dataset, encoding="utf-8") if line.strip()]

    report = {}
    for mode in modes:
        per = {"recall@10": [], "mrr": [], "ndcg@10": [], "mono": [], "cross": [], "latency": []}
        for row in rows:
            t0 = time.perf_counter()
            r = client.post("/api/v1/search", json={"query": row["query"], "mode": mode, "top_k": 10, "rerank": rerank})
            r.raise_for_status()
            per["latency"].append((time.perf_counter() - t0) * 1000)
            ranked = [res["titre"] for res in r.json()["resultats"]]
            relevant = set(row["relevant_titles"])
            rec = recall_at_k(ranked, relevant, 10)
            per["recall@10"].append(rec)
            per["mrr"].append(mrr(ranked, relevant))
            nd = ndcg_at_k(ranked, relevant, 10)
            per["ndcg@10"].append(nd)
            (per["cross"] if row.get("cross_lingual") else per["mono"]).append(nd)

        lat = sorted(per["latency"])
        res = {m: round(statistics.mean(per[m]), 4) for m in ("recall@10", "mrr", "ndcg@10")}
        res["latence_p95_ms"] = round(lat[int(0.95 * (len(lat) - 1))], 1)
        if per["mono"] and per["cross"]:
            res["ecart_cross_lingue_points"] = round(
                (statistics.mean(per["mono"]) - statistics.mean(per["cross"])) * 100, 1)
        res["objectifs_atteints"] = all(res[m] >= t for m, t in TARGETS.items()) and res["latence_p95_ms"] < 500
        report[mode] = res
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--dataset", default="eval/dataset.sample.jsonl")
    ap.add_argument("--email", default="admin@p23.local")
    ap.add_argument("--password", default="admin1234")
    ap.add_argument("--modes", nargs="+", default=["semantic", "lexical", "hybrid"])
    ap.add_argument("--rerank", action="store_true", default=None)
    a = ap.parse_args()
    print(json.dumps(run(a.api, a.dataset, a.email, a.password, a.modes, a.rerank), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""Check the indexed public NIST sample. Use --generate to request one Gemini answer."""
import argparse
import os
import httpx

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("base", help="Backend URL, including /api")
parser.add_argument("--generate", action="store_true")
args = parser.parse_args()
question = "What are the four high-level functions that compose the AI RMF Core?"
scope = {"document_ids": ["NIST.AI.100-1"], "retrieval_mode": "hybrid"}
terms = {"GOVERN", "MAP", "MEASURE", "MANAGE"}


def contains_functions(text):
    return all(term in text.upper() for term in terms)


token = os.environ.get("POLICYPILOT_ACCESS_TOKEN")
if token and not args.base.startswith("https://"):
    raise SystemExit("Use the trusted HTTPS backend URL with an access token.")
headers = {"Authorization": "Bearer " + token} if token else {}
with httpx.Client(base_url=args.base.rstrip("/") + "/", headers=headers, timeout=120) as client:
    hits = client.post("documents/retrieve", json=dict(scope, query=question, top_k=5))
    hits.raise_for_status()
    chunks = [item["chunk"] for item in hits.json()["results"]]
    if not any(c["document_id"] in scope["document_ids"] and
               contains_functions(c["original_text"]) for c in chunks):
        raise SystemExit("No supporting passage. Check the NIST document index.")
    print("Retrieved evidence for all four functions.")
    if args.generate:
        result = client.post("query", json=dict(scope, question=question, top_k=5))
        if not result.is_success:
            raise SystemExit(f"Generation failed (HTTP {result.status_code}). Check provider access.")
        data = result.json()
        if not contains_functions(data["answer"]) or not any(
            citation["document_id"] in scope["document_ids"]
            and contains_functions(citation["source_text"]) for citation in data["citations"]
        ):
            raise SystemExit("Answer or supporting NIST citation missing.")
        print("Generated answer and citation contain all four functions.")

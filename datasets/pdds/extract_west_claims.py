"""Run modality B (Qwen2.5 via Ollama) over each fetched West PDD to extract the
developer's *claimed* fields — especially the claimed baseline deforestation rate.

Output: datasets/pdds/west/extracted_claims.json
"""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
WEST = os.path.join(HERE, "west")
sys.path.insert(0, os.path.join(HERE, "..", ".."))

from ml.modality_b_nlp.extract.extractor import extract_claims  # noqa: E402
from ml.modality_b_nlp.extract.baseline_rate import extract_baseline_rate  # noqa: E402

index = json.load(open(os.path.join(WEST, "index.json"), encoding="utf-8"))
out = []
for rec in index:
    if not rec.get("txt"):
        out.append({**rec, "extraction_error": "no text"})
        continue
    txt = open(os.path.join(WEST, rec["txt"]), encoding="utf-8").read()
    tag = f"{rec['country']}-{rec['west_id']}"
    try:
        c = extract_claims(txt, provider="ollama")
        # Targeted second pass for the hard baseline-rate field.
        if c.claimed_baseline_deforestation_rate is None:
            br = extract_baseline_rate(txt, area_ha=c.area_ha or None)
            if br is not None:
                c.claimed_baseline_deforestation_rate = br
        row = {
            "country": rec["country"], "west_id": rec["west_id"], "vcs_id": rec.get("vcs_id"),
            "resource_name": rec.get("resource_name"),
            "area_ha": c.area_ha,
            "crediting_period_start": c.crediting_period_start,
            "total_claimed_credits": c.total_claimed_credits,
            "estimated_annual_er_tco2": c.estimated_annual_er_tco2,
            "claimed_baseline_deforestation_rate": c.claimed_baseline_deforestation_rate,
        }
        out.append(row)
        print(f"{tag:16s} area={c.area_ha or 0:>10,.0f} start={c.crediting_period_start} "
              f"credits={c.total_claimed_credits or 0:>12,.0f} "
              f"baseline_rate={c.claimed_baseline_deforestation_rate}")
    except Exception as e:
        out.append({"country": rec["country"], "west_id": rec["west_id"],
                    "extraction_error": f"{type(e).__name__}: {e}"})
        print(f"{tag:16s} EXTRACTION FAILED: {type(e).__name__}: {e}")

with open(os.path.join(WEST, "extracted_claims.json"), "w", encoding="utf-8") as f:
    json.dump(out, f, indent=2)
ok = sum(1 for r in out if r.get("claimed_baseline_deforestation_rate") is not None)
print(f"\nDONE: {len(out)} PDDs processed; baseline rate extracted for {ok}.")

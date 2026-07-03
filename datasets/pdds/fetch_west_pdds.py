"""Fetch the real PDDs for the 17 West-benchmark REDD+ projects from the Verra registry.

For each project: GET the public resourceSummary (keyed by VCS id), find the Project
Description document (PROJ_DESC_* / CCB_PDD_*), download the PDF, and extract its text.
Outputs PDFs + .txt under datasets/pdds/west/.
"""
import csv, json, os, sys, urllib.request, time

HERE = os.path.dirname(os.path.abspath(__file__))
GT = os.path.join(HERE, "..", "labels_west_et_al", "west_ground_truth.csv")
OUT = os.path.join(HERE, "west")
os.makedirs(OUT, exist_ok=True)

API = "https://registry.verra.org/uiapi/resource/resourceSummary/{}"
UA = {"User-Agent": "Mozilla/5.0", "accept": "application/json"}
# West archive id -> candidate Verra VCS ids (digit-transposition / alias handling)
ALIAS = {"1882": ["1882", "1182"]}


def _get(url, timeout=40):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout).read()


def find_pdd_uri(summary):
    """Pick the project-description document; prefer VCS registration PROJ_DESC."""
    cands = []
    for g in summary.get("documentGroups", []):
        gcode = g.get("code", "")
        for doc in g.get("documents", []):
            nm = str(doc.get("documentName", ""))
            up = nm.upper()
            score = 0
            if up.startswith("PROJ_DESC"):
                score = 100
            elif "CCB_PDD" in up or "CCB_PROJ_DESC" in up:
                score = 80
            elif "PROJ_DESC" in up or "_PD_" in up or up.startswith("PD_"):
                score = 60
            if score:
                if "REGISTRATION" in gcode:
                    score += 20
                if "ENG" in up:
                    score += 5
                if "RESUMEN" in up or "SUM" in up or "BORRADOR" in up:
                    score -= 30  # avoid summaries / spanish drafts
                cands.append((score, nm, doc.get("uri")))
    cands.sort(reverse=True)
    return (cands[0][1], cands[0][2]) if cands else (None, None)


def main():
    rows = list(csv.DictReader(open(GT, encoding="utf-8")))
    index = []
    import fitz  # PyMuPDF
    for r in rows:
        country, wid = r["country"], r["west_id"]
        vcs_ids = ALIAS.get(wid, [wid])
        got = False
        for vcs in vcs_ids:
            try:
                summary = json.loads(_get(API.format(vcs)))
            except Exception as e:
                print(f"  {country}-{wid} (VCS{vcs}): summary fail {type(e).__name__}")
                continue
            name = summary.get("resourceName", "")
            nm, uri = find_pdd_uri(summary)
            if not uri:
                print(f"  {country}-{wid} (VCS{vcs}): no PDD doc ({name[:40]})")
                continue
            stem = f"{country}_{wid}"
            pdf_path = os.path.join(OUT, stem + ".pdf")
            try:
                data = _get(uri, timeout=120)
                with open(pdf_path, "wb") as f:
                    f.write(data)
                # extract text
                txt = ""
                with fitz.open(pdf_path) as d:
                    npg = d.page_count
                    for p in d:
                        txt += p.get_text()
                with open(os.path.join(OUT, stem + ".txt"), "w", encoding="utf-8") as f:
                    f.write(txt)
                print(f"  {country}-{wid} (VCS{vcs}): {name[:38]} | {nm[:30]} "
                      f"| {len(data)//1024}KB {npg}pg {len(txt)} chars")
                index.append({"country": country, "west_id": wid, "vcs_id": vcs,
                              "resource_name": name, "pdd_file": nm,
                              "pdf": stem + ".pdf", "txt": stem + ".txt",
                              "n_pages": npg, "n_chars": len(txt)})
                got = True
                break
            except Exception as e:
                print(f"  {country}-{wid} (VCS{vcs}): download/extract fail {type(e).__name__}: {e}")
        if not got:
            index.append({"country": country, "west_id": wid, "vcs_id": None, "error": "no PDD"})
        time.sleep(1)
    with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, indent=2)
    ok = sum(1 for i in index if i.get("pdf"))
    print(f"\nDONE: {ok}/{len(rows)} PDDs fetched. Index -> datasets/pdds/west/index.json")


if __name__ == "__main__":
    main()

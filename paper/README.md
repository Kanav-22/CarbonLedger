# Carbon Ledger — research paper (IEEE conference format)

Source for the paper *"Carbon Ledger: A Dual-Transformer, Claim-versus-Satellite
Reconciliation Layer for Verifiable On-Chain Carbon Credits."*

```
paper/
├── paper.tex        # IEEEtran conference paper (full draft, ~8–10 pp)
├── references.bib   # bibliography
├── figures/         # all figures (see figures/README.md for provenance)
└── README.md        # this file
```

## Build

**Overleaf (easiest):** upload the `paper/` folder, set the compiler to *pdfLaTeX*,
press *Recompile*. IEEEtran ships with Overleaf.

**Local (needs a TeX distribution — TeX Live / MiKTeX):**

```bash
cd paper
pdflatex paper
bibtex paper
pdflatex paper
pdflatex paper
```

> A LaTeX toolchain was not installed in the authoring environment, so the PDF was
> not built here; the source is standard IEEEtran and compiles as above. The
> system-architecture, component, and swim-lane diagrams are native TikZ (no external
> assets); the remaining figures are real PNGs in `figures/`.

## Status of the draft

- Real, embedded numbers: EuroSAT ViT 97.5% test acc; illustrative benchmark
  P/R/F1/Acc = 1.00, Spearman 0.94; West et al. real-data characterisation (35
  projects, 6 countries, 652,300 polygon-year rows; 30/34 below-buffer).
- One screenshot placeholder (the dApp report view) with capture instructions in
  `figures/README.md`.
- Honest scoping of the full West et al. per-project precision/recall as future work
  (requires synthetic-control replication + PDD retrieval not in the archive).

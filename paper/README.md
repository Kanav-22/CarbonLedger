# CarbonLedger research paper (IEEE conference format)

Source for the paper *"CarbonLedger: A Claim-versus-Satellite Reconciliation Layer for Verifiable On-Chain Carbon Credits."*

```text
paper/
|-- paper.tex        # IEEEtran conference paper
|-- references.bib   # bibliography
|-- figures/         # all figures (see figures/README.md for provenance)
`-- README.md        # this file
```

## Build

**Overleaf (easiest):** upload the `paper/` folder, set the compiler to *pdfLaTeX*,
press *Recompile*. IEEEtran ships with Overleaf.

**Local (needs a TeX distribution: TeX Live or MiKTeX):**

```bash
cd paper
pdflatex paper
bibtex paper
pdflatex paper
pdflatex paper
```

The source is standard IEEEtran. The system-architecture, component, and swim-lane
diagrams are native TikZ; the remaining figures are real PNG artifacts in
`figures/`.

## Status of the draft

- Real embedded numbers: EuroSAT DeiT/ViT `97.5%` test accuracy; West-17 benchmark
  precision `1.00` (Wilson `[0.76,1.00]`), recall `0.75` (`[0.51,0.90]`), F1
  `0.86` (`[0.69,0.97]`), accuracy `0.76`, rank correlation `0.70`
  (`[0.31,0.90]`), and confusion `TP 12 / FP 0 / FN 4 / TN 1`.
- Ablations are embedded: synthetic control raises recall from `0.50` to `0.75`;
  the no-transformer baseline reaches F1 `0.22`.
- Sensitivity and scope are documented: the threshold sweep keeps F1 in
  `[0.81,0.90]`, and the 35-project observable axis reports `30/34`
  below-buffer projects.
- The dApp report-view figure is wired as `figures/report_ui.png` when the local
  screenshot capture is available.
- The paper is intentionally explicit that the West benchmark automates West et
  al.'s method on West's own replication archive rather than claiming independent
  rediscovery.

# AdaptSYN-Shield — Complete Project & Paper Bundle

**Paper Title:** *AdaptSYN-Shield: A Three-Phase Adaptive, Zero-Polling, and Anti-TCAM-Bloat Framework for TCP SYN Flood Mitigation in SDN*  
**Authors:** Sakib Sadman, Razoanur Rahman, Rahatul Islam Ratul

---

## Directory Contents

- `paper.tex` — Complete 6-page IEEE conference paper (`\documentclass[conference]{IEEEtran}`) populated strictly from the real CSV results.
- `charts/` — 4 publication-ready 300-DPI PNG charts ready for Overleaf & PowerPoint:
  - `fig1_tcam_spoofed.png` — OVS `s4` flow table entries under spoofed SYN flood
  - `fig2_cpu_packetin.png` — POX CPU% & control-plane `Packet-In/s`
  - `fig3_legit_survival.png` — Legitimate HTTP 200 survival rate & botnet latency
  - `fig4_flashcrowd_fpr.png` — Flash crowd false positives & HTTP 200 success rate
- `results/` — All 11 real experimental CSVs (9 per-scenario files, `n=60` samples each + 2 controller logs).
- `adaptsyn_shield.py` — AdaptSYN-Shield POX controller (symlink to `~/pox/ext/adaptsyn_shield.py`).
- `sfdam_baseline.py` — Simplified SF-DaM baseline POX controller (symlink to `~/pox/ext/sfdam_baseline.py`).
- `topology.py` — Custom Mininet topology (`1` core switch `s1`, `3` edge switches `s2–s4`, `12` hosts `h1–h12`, OpenFlow 1.0).
- `run_experiments.py` — Automated Mininet + POX 60-second benchmark runner.
- `plot_results.py` — Generates all 4 300-DPI PNG charts from `results/*.csv`.

---

## Quick Overleaf Instructions (Windows 11)

1. Extract `sdn_project_bundle.zip`.
2. Open [overleaf.com](https://www.overleaf.com/) → **New Project** → **Blank Project** (or IEEE Conference Template).
3. Upload `paper.tex` and the 4 PNGs from `charts/` (`fig1_tcam_spoofed.png` to `fig4_flashcrowd_fpr.png`) to the project root folder.
4. Edit the placeholder affiliation/email lines (`@example.edu`) inside `\author{...}` in `paper.tex`.
5. Click **Recompile** → **Download PDF**.

---

## Exact Summary Results (Real CSV Data, `n = 60` samples/run)

| Scenario | Controller Mode | Mean Flows (`s4`) | Max Flows (`s4`) | End Flows (`s4`) | Mean CPU (%) | Max CPU (%) | HTTP 200 Survival | Mean / Max Latency (ms) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Spoofed | No Defense (`l2_learning`) | 5,718.02 | 6,526 | 6,198 | 61.21 | 72.70 | 100.0% (60/60) | 23.75 / 61.51 |
| Spoofed | SF-DaM Baseline | 15,404.07 | 28,925 | 28,925 | 0.08 | 1.00 | 100.0% (60/60) | 159.73 / 694.38 |
| Spoofed | **AdaptSYN-Shield** | **80.02** | **207** | **3** | **0.08** | **1.00** | **100.0% (60/60)** | **92.93 / 135.44** |
| Botnet | No Defense (`l2_learning`) | 16,842.92 | 25,501 | 15,583 | 90.34 | 99.20 | 35.0% (21/60) | 1,602.06 / 2,019.04 |
| Botnet | SF-DaM Baseline | 81.32 | 208 | 4 | 0.08 | 1.00 | 100.0% (60/60) | 138.10 / 262.09 |
| Botnet | **AdaptSYN-Shield** | **76.25** | **208** | **4** | **1.02** | **11.20** | **100.0% (60/60)** | **290.94 / 1,408.45** |
| Flash Crowd | No Defense (`l2_learning`) | 51.95 | 358 | 1 | 2.95 | 63.80 | 100.0% (60/60) | 10.29 / 47.70 |
| Flash Crowd | SF-DaM Baseline | 41.28 | 205 | 1 | 0.67 | 36.60 | 1.7% (1/60) | 1,968.59 / 2,005.45 |
| Flash Crowd | **AdaptSYN-Shield** | **79.43** | **205** | **1** | **0.07** | **1.00** | **100.0% (60/60)** | **91.93 / 145.34** |

### Headline Comparisons (AdaptSYN-Shield)
- **Spoofed:** `-99.48%` mean flows, `-99.28%` max flows, `-99.99%` end flows vs. SF-DaM; `-98.60%` mean flows and `-99.86%` mean CPU vs. No Defense; `-41.82%` mean latency and `-80.49%` max latency vs. SF-DaM.
- **Botnet:** `100.0%` HTTP 200 survival vs. `35.0%` No Defense (`+65.0 pp`), `-99.55%` mean flows, `-98.87%` mean CPU, `-81.84%` mean latency vs. No Defense; `-6.23%` mean flows vs. SF-DaM.
- **Flash Crowd:** `100.0%` HTTP 200 survival vs. `1.7%` SF-DaM (`+98.3 pp`), `-95.33%` mean latency, `-90.02%` mean CPU, `-97.27%` max CPU vs. SF-DaM; `-98.43%` max CPU and `-42.74%` max flows vs. No Defense.

### Measurement Note
- `results/controller_sfdam.csv` (321 rows, clean 1.002 s cadence) captures the `flashcrowd` run: peak `741 Packet-In/s` and `false_positives_count = 4` for 60 consecutive seconds.
- `results/controller_adaptsyn.csv` (986 rows) was overwritten/interleaved across sequential launches (timestamp regression `Δt_min = -455.88 s`, `packet_in_per_sec = 0`); disclosed transparently in Section V-E of `paper.tex`. All 9 per-scenario CSVs (`<mode>_<test>.csv`) are clean and non-overlapping.

---

## Environment & Re-run Commands (Ubuntu 22.04.5 LTS)

- **Python:** 3.10.12
- **Mininet:** 2.3.0
- **Open vSwitch:** 2.17.12 (`OpenFlow10`)
- **POX:** `gar-experimental` (Python 3 branch) at `~/pox`

```bash
# Link controllers into POX
ln -sf ~/sdn_project/adaptsyn_shield.py ~/pox/ext/adaptsyn_shield.py
ln -sf ~/sdn_project/sfdam_baseline.py ~/pox/ext/sfdam_baseline.py

# Run benchmarks
for mode in adaptsyn sfdam nodefense; do
  for test in spoofed botnet flashcrowd; do
    sudo python3 ~/sdn_project/run_experiments.py --mode "$mode" --test "$test"
  done
done

# Regenerate charts
python3 ~/sdn_project/plot_results.py
```
# AdaptSYN_Shield_Defense

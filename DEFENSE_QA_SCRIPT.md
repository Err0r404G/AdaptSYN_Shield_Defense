# AdaptSYN-Shield — Defense Speaking Script & Committee Q&A

**Presentation:** `AdaptSYN_Shield_Defense.pptx` (12 slides, ~10–11 minutes, aligned to the 6-part guideline)  
**Presenters:** Sakib Sadman, Razoanur Rahman, Rahatul Islam Ratul  
**Strict Data Integrity Rule:** Every number below comes directly from `results/*.csv` (`n = 60` samples/run).

---

## Part 1: Slide-by-Slide Speaking Script (~10 Minutes)

### Slide 1 — Title Slide (~30s)
> "Good morning/afternoon, respected committee members. Today we present **AdaptSYN-Shield**, a three-phase, zero-polling, and anti-TCAM-bloat defense framework for mitigating TCP SYN floods in Software-Defined Networking. Our work was implemented and evaluated in a real Ubuntu 22.04.5 LTS testbed using Mininet 2.3.0, Open vSwitch 2.17.12 with OpenFlow 1.0, and the POX controller."

### Slide 2 — 1. Introduction: Problem Motivation & Objectives (~60s)
> "OpenFlow decouples the control and data planes, which gives us programmability but introduces two coupled bottlenecks under TCP SYN flooding: **control-plane CPU saturation** from `Packet-In` floods and **TCAM exhaustion** on switches.
> Specifically, existing defenses struggle across three traffic patterns:
> 1. **IP-spoofed floods**, where installing one drop rule per forged IP causes linear TCAM bloat—our SF-DaM baseline hit **28,925** flow entries in 60 seconds.
> 2. **Distributed botnet floods**, where attackers use genuine ARP-bound MAC/IP pairs, pushing an unprotected L2 controller to **99.2% peak CPU** and dropping legitimate HTTP survival to **35.0%**.
> 3. **Legitimate flash crowds**, where fixed rate thresholds falsely block benign users—SF-DaM blocked all 4 legitimate clients for 60 consecutive seconds, collapsing HTTP 200 success to **1.7%**."

### Slide 3 — 2. Literature Review (~45s)
> "When we compare recent SDN defenses—such as SF-DaM, SLICOTS, SYN-Guard, OPERETTA, DOCUS, and ML-based classifiers—each leaves at least one gap: periodic `ofp_flow_stats_request` polling wastes control-plane bandwidth, per-IP rules bloat TCAM, proxy designs add per-connection controller overhead, or static thresholds trigger false positives during flash crowds. AdaptSYN-Shield addresses all three gaps simultaneously without ML training overhead."

### Slide 4 — 3. Methodology (a. Scenario & Topology) (~45s)
> "We built a custom 4-switch tree topology (`SDNBenchmarkTopo`): core switch `s1`, edge switches `s2–s4`, victim HTTP server `h1` on `s2`, legitimate clients `h2–h9`, and attackers `h10–h12` on `s4`. After `pingAll()` warmup, we ran 60-tick benchmarks across three modes—No Defense, SF-DaM (`K=20`, 2s polling), and AdaptSYN-Shield—under three workloads: ~1,000/s randomized spoofed flood (`h10`), ~1,500/s 3-host botnet flood (`h10–h12`), and a 4-client ApacheBench flash crowd (`h2–h5`)."

### Slide 5 — 3. Methodology (b. System Flowchart) (~75s)
> "AdaptSYN-Shield operates in three tightly coupled phases:
> - **Phase 1 (Whitelist-First Spoof Shield):** We dynamically bind `(dpid, port, MAC, IP)` on edge access ports where at most one MAC is observed, ignoring inter-switch trunks. Once more than **5 spoofed SYNs/s** arrive on an access port, instead of installing one rule per forged IP, we install **exactly two rules**: Priority **350 ALLOW** for the legitimate bound tuple and Priority **300 DROP** (`idle_timeout=60s`) for all other TCP traffic on that port. That bounds spoof-shield TCAM to **$O(1)$—2 rules per attacking port**.
> - **Phase 2 (Adaptive EWMA Rate Monitor):** For traffic passing Phase 1, we track per-host 1-second SYN rates against $K_t = \max(15, \mu_t + 3\sigma_t)$ with $\alpha=0.2$, updated **only** from benign windows so attackers cannot poison the baseline.
> - **Phase 3 (Zero-Polling Passive Handshake & Grace):** Instead of polling switches, we count completed 3-way handshakes once per 4-tuple to compute $\gamma = \text{ACKs}/\text{SYNs}$. If $\gamma \ge 0.30$, the host receives a **10s Trust Token**. If $\gamma < 0.30$, it enters a **2s micro-probation** window so in-flight legitimate handshakes can finish; only if it still fails do we install a Priority **400 DROP** with graduated timeouts (`30s -> 60s -> 120s`)."

### Slide 6 — 4. Algorithm Comparison vs. SF-DaM (Rabed et al., 2026) (~45s)
> "Comparing our algorithm directly against SF-DaM explains why ours achieves better results: where SF-DaM installs one DROP rule per forged IP ($O(N)$ TCAM), uses a static $K=20$ threshold, and polls switches every 2.0s, AdaptSYN-Shield uses a Whitelist-First 2-rule shield ($O(1)$ TCAM), a poison-proof EWMA threshold, and zero-polling passive $\gamma$ verification with a 2s micro-probation and 10s Trust Token—yielding **-99.48%** fewer spoofed flows and **+98.3 percentage points** higher flash crowd survival."

### Slide 7 — 5. Analysis (Chart 1): TCAM Bloat (`fig1_tcam_spoofed.png`) (~50s)
> "In the spoofed flood, SF-DaM's per-IP blacklisting grows linearly to **28,925** entries on `s4` (mean **15,404.07**). AdaptSYN-Shield's 2-rule shield triggers immediately; once warmup flows expire, the table collapses to **3 lines** (2 defense rules plus the 1-line `ovs-ofctl` header)—a **99.48%** reduction in mean flows and **99.99%** reduction in steady-state entries, while also cutting mean HTTP latency by **41.82%** vs. SF-DaM (**92.93 ms** vs. **159.73 ms**)."

### Slide 8 — 5. Analysis (Chart 2): Control-Plane Overhead (`fig2_cpu_packetin.png`) (~50s)
> "On the left, No Defense saturates at **61.21%** mean CPU in the spoofed flood and **90.34%** in the botnet flood. AdaptSYN-Shield cuts spoofed mean CPU by **99.86%** to **0.08%**, and botnet mean CPU by **98.87%** to **1.02%**. On the right, `controller_sfdam.csv` captures SF-DaM's flash-crowd `Packet-In` spike peaking at **741/s**. We also transparently note that `controller_adaptsyn.csv` suffered multi-run interleaving, which we disclose in Section V-E of the paper."

### Slide 9 — 5. Analysis (Chart 3): Legitimate Survival & Latency (`fig3_legit_survival.png`) (~50s)
> "Under the 3-attacker botnet flood, No Defense collapses to **35.0% (21/60)** HTTP 200 survival and **1,602.06 ms** mean latency. AdaptSYN-Shield restores **100.0% (60/60)** survival (**+65.0 percentage points**) and cuts mean latency by **81.84%** to **290.94 ms**. Notice the brief **1,408.45 ms** peak during the 2-second micro-probation window—that is an intentional design trade-off to avoid false positives on flash crowds."

### Slide 10 — 5. Analysis (Chart 4): Flash Crowd Resilience (`fig4_flashcrowd_fpr.png`) (~50s)
> "That trade-off pays off dramatically in the flash crowd test. SF-DaM's fixed `K=20` blocks all **4** legitimate ApacheBench clients for **60 consecutive seconds**, dropping HTTP 200 success to **1.7% (1/60)**. AdaptSYN-Shield recognizes $\gamma \ge 0.30$, issues 10s Trust Tokens, and sustains **100.0% (60/60)** delivery with **95.33% lower mean latency** (**91.93 ms** vs. **1,968.59 ms**) and **90.02% lower CPU** (**0.07%** vs. **0.67%**)."

### Slide 11 — 5. Analysis: Complete Summary Table (~30s)
> "This table consolidates all 9 real benchmark runs (`n=60` samples each). Across every scenario, AdaptSYN-Shield is the only controller that simultaneously maintains **100.0%** legitimate survival, **$O(1)$** spoof-shield TCAM footprint, and **sub-1.1%** mean controller CPU."

### Slide 12 — 6. Conclusion, Limitations & Q&A (~35s)
> "To conclude, we transparently note four limitations: OpenFlow 1.0's lack of TCP flag matching, the `controller_adaptsyn.csv` multi-run overwrite, single-run software OVS evaluation, and single-controller scope. Overall, AdaptSYN-Shield achieves 99.48% fewer spoofed flows, zero switch polling, and 100.0% HTTP survival across all three scenarios. Thank you—we welcome your questions."

---

## Part 2: Committee Q&A Prep

### Q1: Why did you use OpenFlow 1.0, and doesn't lacking TCP flag matching hurt Phase 1?
- **Direct Answer:** POX (`gar-experimental`) natively targets **OpenFlow 1.0**, which cannot match individual TCP flags (`SYN` vs. `ACK`).
- **How AdaptSYN-Shield handles it cleanly:**
  1. For normal/established traffic, pure `SYN` and `SYN-ACK` packets are forwarded via `Packet-Out` so the controller observes the final `ACK` and installs a Priority `200` fast-path rule (`idle_timeout=15s`).
  2. When Phase 1 triggers (`>5` spoofed SYNs/s on an access port), Priority `350` ALLOW steers the legitimate bound `(MAC, IP)` tuple to `OFPP_CONTROLLER`, while Priority `300` DROP drops *all other non-whitelisted TCP traffic* on that port (`idle_timeout=60s`). On a 1-host-per-port access switch, any non-whitelisted `(MAC, IP)` on that port is spoofed anyway, so dropping all non-whitelisted TCP on that port is completely safe.
  3. **Upgrade path:** Porting to OpenFlow 1.3+ or P4 allows matching `tcp_flags=SYN` directly in the data plane.

### Q2: Why is AdaptSYN-Shield's botnet mean latency (290.94 ms, max 1,408.45 ms) and CPU (1.02%) higher than SF-DaM (138.10 ms, 0.08%)?
- **Direct Answer:** That is an **intentional responsiveness vs. false-positive trade-off** from our **2-second micro-probation** window.
- **Explanation:** SF-DaM blocks any host exceeding `K=20` immediately at SYN #21. That is slightly faster against a pure botnet, but **catastrophic** for legitimate flash crowds—SF-DaM blocked all 4 ApacheBench clients for 60s (`1.7%` HTTP 200). AdaptSYN-Shield keeps borderline hosts observable for 2 seconds so in-flight legitimate 3-way handshakes can complete, then hard-blocks confirmed attackers with Priority `400` DROP (`30s -> 60s -> 120s`). The result: **100.0% survival in both botnet AND flash crowd**.

### Q3: Why does `controller_adaptsyn.csv` show `packet_in_per_sec = 0` and a timestamp jump (`Δt_min = -455.88 s`)?
- **Direct Answer:** Both `adaptsyn_shield.py` and `sfdam_baseline.py` wrote to fixed filenames (`controller_adaptsyn.csv` and `controller_sfdam.csv`). Across sequential benchmark launches, `controller_adaptsyn.csv` (986 rows) was overwritten/interleaved, whereas `controller_sfdam.csv` (321 rows, 1.002s cadence) cleanly captured the `flashcrowd` run (`741 Packet-In/s` peak, `false_positives_count = 4` for 60s).
- **Why our core results remain 100% valid:** All **9 per-scenario CSVs** (`<mode>_<test>.csv`, 60 samples each) are completely clean, non-overlapping, and independently measure `ovs_flow_count`, `pox_cpu_percent`, `http_status`, and `http_latency_ms`. We disclosed this transparently in Section V-E of `paper.tex` and will add per-run timestamped filenames in future runs.

### Q4: How does AdaptSYN-Shield compare to SF-DaM overall?
- **Spoofed SYN Flood:** `-99.48%` mean flows (`80.02` vs `15,404.07`), `-99.99%` steady-state end flows (`3` vs `28,925`), `-41.82%` mean latency (`92.93 ms` vs `159.73 ms`), `-80.49%` max latency (`135.44 ms` vs `694.38 ms`).
- **Botnet SYN Flood:** Both achieve `100.0%` HTTP 200 survival (vs `35.0%` No Defense); AdaptSYN-Shield uses `-6.23%` fewer mean flows (`76.25` vs `81.32`).
- **Flash Crowd:** `+98.3 pp` HTTP 200 survival (`100.0%` vs `1.7%`), `-95.33%` mean latency (`91.93 ms` vs `1,968.59 ms`), `-90.02%` mean CPU (`0.07%` vs `0.67%`), and **zero** active `ofp_flow_stats_request` polling (vs SF-DaM's 2.0s polling).

### Q5: Can an attacker gradually poison the EWMA threshold $K_t$ upward?
- **Direct Answer:** No. $(\mu_t, \sigma_t^2)$ are updated **strictly from benign windows**—either normal traffic ($r_h(t) \le K_t$) or Trust-Token-verified bursts ($\gamma_h \ge 0.30$). Unverified high-rate SYN floods never enter the EWMA update equation.

### Q6: What happens if a switch port is an inter-switch trunk or connects multiple hosts?
- **Direct Answer:** Phase 1 tracks the set of distinct source MACs $\mathcal{M}(\text{dpid}, p)$ per port and classifies a port as an edge/access port **only** while $|\mathcal{M}(\text{dpid}, p)| \le 1$. Trunk ports quickly observe multiple MACs and are excluded from Phase 1 port-level lockdown. Additionally, `home(m, ip)` is recorded on the **first-seen** edge switch (`setdefault`), preventing core switches from overwriting edge provenance or double-counting SYNs.

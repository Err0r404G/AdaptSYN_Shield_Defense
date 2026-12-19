#!/usr/bin/env python3
"""
Generate 4 publication-quality 300-DPI PNG charts from real benchmark CSVs.

Reads real CSVs from ~/sdn_project/results/:
    - <mode>_spoofed.csv       (mode in adaptsyn, sfdam, nodefense)
    - <mode>_botnet.csv
    - <mode>_flashcrowd.csv
    - controller_adaptsyn.csv
    - controller_sfdam.csv

Saves charts to ~/sdn_project/charts/:
    - fig1_tcam_spoofed.png
    - fig2_cpu_packetin.png
    - fig3_legit_survival.png
    - fig4_flashcrowd_fpr.png

Never fabricates or synthesizes data: missing CSVs are skipped with a warning.
"""

import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import StrMethodFormatter
import numpy as np
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(BASE_DIR, "results")
CHARTS_DIR = os.path.join(BASE_DIR, "charts")

MODES = ("adaptsyn", "sfdam", "nodefense")
MODE_LABELS = {
    "adaptsyn": "AdaptSYN-Shield",
    "sfdam": "SF-DaM Baseline",
    "nodefense": "No Defense (L2)",
}
MODE_COLORS = {
    "adaptsyn": "#1b9e77",
    "sfdam": "#d95f02",
    "nodefense": "#7570b3",
}
MODE_STYLES = {
    "adaptsyn": "-",
    "sfdam": "--",
    "nodefense": ":",
}


def _setup_style():
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
        "font.size": 10,
        "axes.titlesize": 11.5,
        "axes.titleweight": "bold",
        "axes.titlepad": 8,
        "axes.labelsize": 10,
        "axes.labelweight": "bold",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#475569",
        "axes.linewidth": 0.9,
        "legend.fontsize": 9,
        "legend.framealpha": 0.92,
        "legend.edgecolor": "#cbd5e1",
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "axes.grid": True,
        "grid.alpha": 0.28,
        "grid.linestyle": "--",
        "grid.color": "#94a3b8",
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.12,
    })


def _load_csv(filename):
    path = os.path.join(RESULTS_DIR, filename)
    if not os.path.isfile(path):
        print(f"[plot_results] Skipping missing CSV: {path}")
        return None
    try:
        df = pd.read_csv(path)
        if df.empty:
            print(f"[plot_results] Skipping empty CSV: {path}")
            return None
        return df
    except Exception as exc:
        print(f"[plot_results] Failed to read {path}: {exc}")
        return None


def _add_elapsed_axis(df):
    """Ensure a relative elapsed_s column exists for controller CSVs."""
    if "elapsed_s" in df.columns:
        return df["elapsed_s"].to_numpy(dtype=float)
    ts = df["timestamp"].to_numpy(dtype=float)
    return ts - ts[0]


def plot_fig1_tcam_spoofed():
    """Fig 1: OVS s4 flow table entries over time during spoofed SYN flood."""
    series = {}
    for mode in MODES:
        df = _load_csv(f"{mode}_spoofed.csv")
        if df is not None and "ovs_flow_count" in df.columns:
            series[mode] = df

    if not series:
        print("[plot_results] fig1_tcam_spoofed.png skipped (no *_spoofed.csv found).")
        return False

    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    for mode, df in series.items():
        x = _add_elapsed_axis(df)
        y = df["ovs_flow_count"].to_numpy(dtype=float)
        ax.plot(
            x, y,
            label=MODE_LABELS[mode],
            color=MODE_COLORS[mode],
            linestyle=MODE_STYLES[mode],
            linewidth=2.0,
        )

    ax.set_title("TCAM / OVS Flow Table Growth During Spoofed SYN Flood (s4)")
    ax.set_xlabel("Elapsed Time (s)")
    ax.set_ylabel("OVS Flow Entries on s4 (count)")
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax.set_ylim(bottom=0)
    if "sfdam" in series:
        df_s = series["sfdam"]
        xs = _add_elapsed_axis(df_s)
        ys = df_s["ovs_flow_count"].to_numpy(dtype=float)
        idx_max = int(np.argmax(ys))
        ax.annotate(
            f"SF-DaM peak: {int(ys[idx_max]):,}",
            xy=(xs[idx_max], ys[idx_max]),
            xytext=(xs[idx_max] - 28, ys[idx_max] * 0.92),
            fontsize=8.5, fontweight="bold", color=MODE_COLORS["sfdam"],
            arrowprops=dict(arrowstyle="->", color=MODE_COLORS["sfdam"], lw=1.0),
        )
    if "adaptsyn" in series:
        df_a = series["adaptsyn"]
        xa = _add_elapsed_axis(df_a)
        ya = df_a["ovs_flow_count"].to_numpy(dtype=float)
        ax.annotate(
            f"AdaptSYN steady: {int(ya[-1])} lines",
            xy=(xa[-1], ya[-1]),
            xytext=(xa[-1] - 24, 3200),
            fontsize=8.5, fontweight="bold", color=MODE_COLORS["adaptsyn"],
            arrowprops=dict(arrowstyle="->", color=MODE_COLORS["adaptsyn"], lw=1.0),
        )
    ax.legend(frameon=True, loc="upper left")
    fig.tight_layout()

    out = os.path.join(CHARTS_DIR, "fig1_tcam_spoofed.png")
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print(f"[plot_results] Saved {out}")
    return True


def plot_fig2_cpu_packetin():
    """Fig 2: POX controller CPU% and Packet-In/sec comparison."""
    exp_series = {}
    for mode in MODES:
        df = _load_csv(f"{mode}_spoofed.csv")
        if df is not None and "pox_cpu_percent" in df.columns:
            exp_series[mode] = df

    ctrl_series = {}
    for mode in ("adaptsyn", "sfdam"):
        df = _load_csv(f"controller_{mode}.csv")
        if df is not None and "packet_in_per_sec" in df.columns:
            ctrl_series[mode] = df

    if not exp_series and not ctrl_series:
        print("[plot_results] fig2_cpu_packetin.png skipped (no spoofed or controller CSVs found).")
        return False

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.4))

    # Left panel: CPU%
    if exp_series:
        for mode, df in exp_series.items():
            x = _add_elapsed_axis(df)
            ax1.plot(
                x, df["pox_cpu_percent"].to_numpy(dtype=float),
                label=MODE_LABELS[mode],
                color=MODE_COLORS[mode],
                linestyle=MODE_STYLES[mode],
                linewidth=2.0,
            )
    elif ctrl_series:
        for mode, df in ctrl_series.items():
            x = _add_elapsed_axis(df)
            ax1.plot(
                x, df["cpu_percent"].to_numpy(dtype=float),
                label=MODE_LABELS[mode],
                color=MODE_COLORS[mode],
                linestyle=MODE_STYLES[mode],
                linewidth=2.0,
            )
    ax1.set_title("POX Controller CPU Utilization")
    ax1.set_xlabel("Elapsed Time (s)")
    ax1.set_ylabel("CPU Usage (%)")
    ax1.set_ylim(bottom=0)
    if ax1.lines:
        ax1.legend(frameon=True, loc="upper right")

    # Right panel: Packet-In/sec
    if ctrl_series:
        for mode, df in ctrl_series.items():
            x = _add_elapsed_axis(df)
            ax2.plot(
                x, df["packet_in_per_sec"].to_numpy(dtype=float),
                label=MODE_LABELS[mode],
                color=MODE_COLORS[mode],
                linestyle=MODE_STYLES[mode],
                linewidth=2.0,
            )
        ax2.legend(frameon=True, loc="upper right")
    else:
        ax2.text(0.5, 0.5, "No controller_*.csv data", ha="center", va="center", transform=ax2.transAxes)

    ax2.set_title("Control-Plane Packet-In Rate")
    ax2.set_xlabel("Elapsed Time (s)")
    ax2.set_ylabel("Packet-In / s")
    ax2.set_ylim(bottom=0)
    if "sfdam" in ctrl_series:
        df_cs = ctrl_series["sfdam"]
        xc = _add_elapsed_axis(df_cs)
        yc = df_cs["packet_in_per_sec"].to_numpy(dtype=float)
        idx_c = int(np.argmax(yc))
        ax2.annotate(
            f"SF-DaM peak: {int(yc[idx_c])}/s",
            xy=(xc[idx_c], yc[idx_c]),
            xytext=(xc[idx_c] + 35, yc[idx_c] * 0.90),
            fontsize=8.5, fontweight="bold", color=MODE_COLORS["sfdam"],
            arrowprops=dict(arrowstyle="->", color=MODE_COLORS["sfdam"], lw=1.0),
        )

    fig.suptitle("Controller Overhead Comparison", fontsize=13, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    out = os.path.join(CHARTS_DIR, "fig2_cpu_packetin.png")
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print(f"[plot_results] Saved {out}")
    return True


def plot_fig3_legit_survival():
    """Fig 3: Legitimate HTTP client survival (success rate & latency) under attack."""
    data = {}
    for test in ("spoofed", "botnet"):
        for mode in MODES:
            df = _load_csv(f"{mode}_{test}.csv")
            if df is not None and "http_latency_ms" in df.columns:
                data[(test, mode)] = df

    if not data:
        print("[plot_results] fig3_legit_survival.png skipped (no spoofed/botnet CSVs found).")
        return False

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.4))

    # Left panel: HTTP 200 survival rate (%) grouped by test scenario
    tests_present = [t for t in ("spoofed", "botnet") if any((t, m) in data for m in MODES)]
    x_pos = np.arange(len(tests_present))
    width = 0.25

    for idx, mode in enumerate(MODES):
        rates = []
        for test in tests_present:
            df = data.get((test, mode))
            if df is not None:
                if "http_ok" in df.columns:
                    rate = df["http_ok"].mean() * 100.0
                else:
                    rate = (df["http_status"] == 200).mean() * 100.0
                rates.append(rate)
            else:
                rates.append(0.0)
        offset = (idx - 1) * width
        bars = ax1.bar(
            x_pos + offset, rates, width,
            label=MODE_LABELS[mode],
            color=MODE_COLORS[mode],
            edgecolor="black",
            linewidth=0.6,
        )
        for bar, val in zip(bars, rates):
            ax1.text(
                bar.get_x() + bar.get_width() / 2.0,
                val + 1.5,
                f"{val:.1f}%",
                ha="center", va="bottom", fontsize=8, fontweight="bold",
            )

    ax1.set_title("Legitimate Client HTTP 200 Survival Rate")
    ax1.set_xticks(x_pos)
    ax1.set_xticklabels([t.capitalize() for t in tests_present])
    ax1.set_ylabel("HTTP 200 Success Rate (%)")
    ax1.set_ylim(0, 112)
    ax1.legend(frameon=True, loc="lower left")

    # Right panel: HTTP latency over time (prefer botnet if present, else spoofed)
    latency_test = "botnet" if any(("botnet", m) in data for m in MODES) else "spoofed"
    for mode in MODES:
        df = data.get((latency_test, mode))
        if df is not None:
            x = _add_elapsed_axis(df)
            ax2.plot(
                x, df["http_latency_ms"].to_numpy(dtype=float),
                label=MODE_LABELS[mode],
                color=MODE_COLORS[mode],
                linestyle=MODE_STYLES[mode],
                linewidth=1.8,
            )

    ax2.set_title(f"Legitimate HTTP Latency ({latency_test.capitalize()} Attack)")
    ax2.set_xlabel("Elapsed Time (s)")
    ax2.set_ylabel("HTTP Response Latency (ms)")
    ax2.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    ax2.set_ylim(bottom=0)
    if ax2.lines:
        ax2.legend(frameon=True, loc="upper right")

    fig.suptitle("Legitimate Traffic Survival Under SYN Floods", fontsize=13, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    out = os.path.join(CHARTS_DIR, "fig3_legit_survival.png")
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print(f"[plot_results] Saved {out}")
    return True


def plot_fig4_flashcrowd_fpr():
    """Fig 4: Flash crowd false positives & HTTP success rate."""
    fc_series = {}
    for mode in MODES:
        df = _load_csv(f"{mode}_flashcrowd.csv")
        if df is not None:
            fc_series[mode] = df

    ctrl_series = {}
    for mode in ("adaptsyn", "sfdam"):
        df = _load_csv(f"controller_{mode}.csv")
        if df is not None and "false_positives_count" in df.columns:
            ctrl_series[mode] = df

    if not fc_series and not ctrl_series:
        print("[plot_results] fig4_flashcrowd_fpr.png skipped (no flashcrowd or controller CSVs found).")
        return False

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.4))

    # Left panel: False Positives count over time from controller CSVs
    if ctrl_series:
        for mode, df in ctrl_series.items():
            x = _add_elapsed_axis(df)
            ax1.plot(
                x, df["false_positives_count"].to_numpy(dtype=float),
                label=MODE_LABELS[mode],
                color=MODE_COLORS[mode],
                linestyle=MODE_STYLES[mode],
                linewidth=2.0,
            )
        ax1.legend(frameon=True, loc="upper right")
    else:
        ax1.text(0.5, 0.5, "No controller_*.csv data", ha="center", va="center", transform=ax1.transAxes)

    ax1.set_title("False Positives Count (Legitimate IPs Blocked)")
    ax1.set_xlabel("Elapsed Time (s)")
    ax1.set_ylabel("Blocked Legitimate IPs (count)")
    ax1.set_ylim(bottom=-0.1)

    # Right panel: Flash crowd HTTP 200 success rate (%)
    if fc_series:
        modes_present = [m for m in MODES if m in fc_series]
        rates = []
        colors = []
        labels = []
        for mode in modes_present:
            df = fc_series[mode]
            if "http_ok" in df.columns:
                rate = df["http_ok"].mean() * 100.0
            else:
                rate = (df["http_status"] == 200).mean() * 100.0
            rates.append(rate)
            colors.append(MODE_COLORS[mode])
            labels.append(MODE_LABELS[mode])

        bars = ax2.bar(labels, rates, color=colors, edgecolor="black", linewidth=0.7, width=0.55)
        for bar, val in zip(bars, rates):
            ax2.text(
                bar.get_x() + bar.get_width() / 2.0,
                val + 1.5,
                f"{val:.1f}%",
                ha="center", va="bottom", fontsize=8.5, fontweight="bold",
            )
        ax2.set_ylim(0, 112)
    else:
        ax2.text(0.5, 0.5, "No *_flashcrowd.csv data", ha="center", va="center", transform=ax2.transAxes)

    ax2.set_title("Flash Crowd HTTP 200 Success Rate")
    ax2.set_ylabel("HTTP 200 Success Rate (%)")

    fig.suptitle("Flash Crowd Resilience & False Positive Analysis", fontsize=13, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    out = os.path.join(CHARTS_DIR, "fig4_flashcrowd_fpr.png")
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print(f"[plot_results] Saved {out}")
    return True


def main():
    _setup_style()
    os.makedirs(CHARTS_DIR, exist_ok=True)

    if not os.path.isdir(RESULTS_DIR):
        print(f"[plot_results] Results directory not found: {RESULTS_DIR}", file=sys.stderr)
        sys.exit(1)

    results = [
        plot_fig1_tcam_spoofed(),
        plot_fig2_cpu_packetin(),
        plot_fig3_legit_survival(),
        plot_fig4_flashcrowd_fpr(),
    ]
    generated = sum(1 for r in results if r)
    print(f"[plot_results] Done: generated {generated}/4 chart(s) in {CHARTS_DIR}.")


if __name__ == "__main__":
    main()

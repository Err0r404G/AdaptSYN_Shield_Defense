#!/usr/bin/env python3
"""
Automated SDN TCP SYN Flood Defense Benchmark Runner.

Usage (requires root for Mininet/OVS):
    sudo python3 ~/sdn_project/run_experiments.py --mode adaptsyn --test spoofed
    sudo python3 ~/sdn_project/run_experiments.py --mode sfdam --test botnet
    sudo python3 ~/sdn_project/run_experiments.py --mode nodefense --test flashcrowd

Modes:
    adaptsyn  -> POX adaptsyn_shield
    sfdam     -> POX sfdam_baseline
    nodefense -> POX forwarding.l2_learning

Tests (60 seconds each):
    spoofed    -> h10 runs hping3 -S --rand-source -p 80 -i u1000 10.0.0.1; h2 curls h1 every 1s
    botnet     -> h10, h11, h12 run hping3 -S -p 80 -i u2000 10.0.0.1; h5 curls h1 every 1s
    flashcrowd -> h2, h3, h4, h5 run ab -n 200 -c 10 http://10.0.0.1/; h2 curls h1 every 1s

Output CSV (written every 1 second):
    ~/sdn_project/results/<mode>_<test>.csv
"""

import argparse
import csv
import os
import pwd
import signal
import socket
import subprocess
import sys
import time

import psutil
from mininet.log import setLogLevel

# Ensure local topology.py is importable regardless of working directory
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from topology import CONTROLLER_IP, CONTROLLER_PORT, build_net


def _resolve_user_home():
    """Return the invoking user's home directory even when run via sudo."""
    sudo_user = os.environ.get("SUDO_USER")
    if sudo_user:
        try:
            return pwd.getpwnam(sudo_user).pw_dir
        except KeyError:
            pass
    return os.path.expanduser("~")


USER_HOME = _resolve_user_home()
POX_DIR = os.path.join(USER_HOME, "pox")
RESULTS_DIR = os.path.join(USER_HOME, "sdn_project", "results")
HTTP_ROOT = "/tmp/sdn_benchmark_http"
TEST_DURATION_SEC = 60

MODE_TO_POX_MODULE = {
    "adaptsyn": "adaptsyn_shield",
    "sfdam": "sfdam_baseline",
    "nodefense": "forwarding.l2_learning",
}

_STOP_REQUESTED = False


def _handle_signal(signum, _frame):
    global _STOP_REQUESTED
    _STOP_REQUESTED = True
    print(f"\n[run_experiments] Signal {signum} received; stopping cleanly...")


def _wait_for_port(host, port, timeout=15.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _STOP_REQUESTED:
            return False
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.5)
            try:
                sock.connect((host, port))
                return True
            except OSError:
                time.sleep(0.25)
    return False


def _find_pox_process():
    """Fallback lookup if using an externally started POX controller."""
    for proc in psutil.process_iter(["pid", "cmdline"]):
        try:
            cmd = " ".join(proc.info.get("cmdline") or [])
            if "pox.py" in cmd:
                return proc
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return None


def _start_pox(mode):
    module = MODE_TO_POX_MODULE[mode]
    pox_script = os.path.join(POX_DIR, "pox.py")
    if not os.path.isfile(pox_script):
        raise FileNotFoundError(f"POX not found at {pox_script}")

    env = os.environ.copy()
    # Ensure POX writes controller_*.csv into the invoking user's ~/sdn_project/results
    env["HOME"] = USER_HOME

    log_path = f"/tmp/pox_{mode}.log"
    log_file = open(log_path, "w")

    cmd = ["python3", pox_script, module]
    print(f"[run_experiments] Starting POX ({mode}): {' '.join(cmd)} (log: {log_path})")
    proc = subprocess.Popen(
        cmd,
        cwd=POX_DIR,
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if not _wait_for_port(CONTROLLER_IP, CONTROLLER_PORT, timeout=15.0):
        proc.terminate()
        log_file.close()
        raise RuntimeError(
            f"POX ({module}) did not open {CONTROLLER_IP}:{CONTROLLER_PORT} within 15s "
            f"(see {log_path})"
        )
    return proc, log_file


def _stop_process(proc, label="process", timeout=3.0):
    if proc is None:
        return
    try:
        if proc.poll() is not None:
            return
        proc.terminate()
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            print(f"[run_experiments] Force killing {label} (pid={proc.pid})")
            proc.kill()
            proc.wait(timeout=2.0)
    except Exception:
        pass


def _prepare_http_root():
    os.makedirs(HTTP_ROOT, exist_ok=True)
    index_path = os.path.join(HTTP_ROOT, "index.html")
    with open(index_path, "w") as f:
        f.write("<!doctype html><html><body><h1>SDN Victim Server</h1></body></html>\n")
    return HTTP_ROOT


def _get_ovs_flow_count(switch_name="s4"):
    """Equivalent of `ovs-ofctl dump-flows s4 | wc -l` without invoking a shell."""
    try:
        res = subprocess.run(
            ["ovs-ofctl", "dump-flows", switch_name],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2.0,
            check=False,
        )
        if res.returncode != 0:
            return -1
        return len(res.stdout.splitlines())
    except Exception:
        return -1


def _probe_http(host, url="http://10.0.0.1/", max_time=2.0):
    """Run curl inside a Mininet host and return (http_status, latency_ms, http_ok)."""
    try:
        out = host.cmd(
            f"curl -s -o /dev/null -w '%{{http_code}} %{{time_total}}' "
            f"--max-time {max_time} {url}"
        ).strip()
        parts = out.split()
        if len(parts) >= 2:
            status = int(parts[0])
            latency_ms = float(parts[1]) * 1000.0
            return status, latency_ms, (1 if status == 200 else 0)
    except Exception:
        pass
    return 0, max_time * 1000.0, 0


def _launch_test_workload(net, test_name):
    """Start attack or flashcrowd generators; return (procs, probe_host, ab_procs)."""
    procs = []
    ab_procs = []

    if test_name == "spoofed":
        h10 = net.get("h10")
        probe_host = net.get("h2")
        p = h10.popen(
            ["hping3", "-S", "--rand-source", "-p", "80", "-i", "u1000", "10.0.0.1"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        procs.append(("h10-hping3", p))

    elif test_name == "botnet":
        probe_host = net.get("h5")
        for hname in ("h10", "h11", "h12"):
            host = net.get(hname)
            p = host.popen(
                ["hping3", "-S", "-p", "80", "-i", "u2000", "10.0.0.1"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            procs.append((f"{hname}-hping3", p))

    elif test_name == "flashcrowd":
        probe_host = net.get("h2")
        for hname in ("h2", "h3", "h4", "h5"):
            host = net.get(hname)
            p = host.popen(
                ["ab", "-n", "200", "-c", "10", "http://10.0.0.1/"],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            procs.append((f"{hname}-ab", p))
            ab_procs.append((hname, p))
    else:
        raise ValueError(f"Unsupported test: {test_name}")

    return procs, probe_host, ab_procs


def run_experiment(mode, test_name, external_pox=False, duration=TEST_DURATION_SEC):
    os.makedirs(RESULTS_DIR, exist_ok=True)
    csv_path = os.path.join(RESULTS_DIR, f"{mode}_{test_name}.csv")

    pox_proc = None
    pox_log_file = None
    pox_ps = None
    net = None
    http_proc = None
    workload_procs = []

    try:
        # 1. Start or attach to POX controller
        if external_pox:
            if not _wait_for_port(CONTROLLER_IP, CONTROLLER_PORT, timeout=5.0):
                raise RuntimeError(
                    f"--external-pox given, but nothing is listening on "
                    f"{CONTROLLER_IP}:{CONTROLLER_PORT}"
                )
            pox_ps = _find_pox_process()
            print(f"[run_experiments] Using external POX (pid={pox_ps.pid if pox_ps else 'N/A'})")
        else:
            pox_proc, pox_log_file = _start_pox(mode)
            pox_ps = psutil.Process(pox_proc.pid)

        if pox_ps is not None:
            pox_ps.cpu_percent(interval=None)  # prime CPU baseline

        # 2. Build and start Mininet topology
        setLogLevel("info")
        net = build_net(CONTROLLER_IP, CONTROLLER_PORT)
        net.start()
        if not net.waitConnected(timeout=15):
            raise RuntimeError("Mininet switches failed to connect to POX controller.")

        # 3. Start HTTP victim server on h1
        http_root = _prepare_http_root()
        h1 = net.get("h1")
        http_proc = h1.popen(
            ["python3", "-m", "http.server", "80", "--directory", http_root],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(1.0)

        # 4. Warm up ARP and dynamic controller bindings
        print("[run_experiments] Warming up ARP with pingall...")
        loss = net.pingAll()
        print(f"[run_experiments] ARP warmup complete (loss={loss:.1f}%).")
        time.sleep(2.0)

        # Prime CPU% right before timed run
        if pox_ps is not None:
            pox_ps.cpu_percent(interval=None)

        # 5. Launch test workload
        print(f"[run_experiments] Starting {duration}s test: mode={mode}, test={test_name}")
        workload_procs, probe_host, ab_procs = _launch_test_workload(net, test_name)

        # 6. Collect 1-second telemetry into CSV
        with open(csv_path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                "timestamp",
                "elapsed_s",
                "ovs_flow_count",
                "pox_cpu_percent",
                "http_status",
                "http_latency_ms",
                "http_ok",
            ])
            f.flush()

            start_mono = time.monotonic()
            for tick in range(duration):
                if _STOP_REQUESTED:
                    break

                flow_count = _get_ovs_flow_count("s4")
                try:
                    cpu_pct = pox_ps.cpu_percent(interval=None) if pox_ps else 0.0
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    cpu_pct = 0.0

                http_status, latency_ms, http_ok = _probe_http(probe_host)
                elapsed_s = time.monotonic() - start_mono

                writer.writerow([
                    f"{time.time():.3f}",
                    f"{elapsed_s:.2f}",
                    flow_count,
                    f"{cpu_pct:.2f}",
                    http_status,
                    f"{latency_ms:.2f}",
                    http_ok,
                ])
                f.flush()

                print(
                    f"  t={tick + 1:2d}/{duration}s | flows(s4)={flow_count:5d} | "
                    f"cpu={cpu_pct:5.1f}% | http={http_status} ({latency_ms:6.1f} ms)"
                )

                next_deadline = start_mono + (tick + 1)
                sleep_for = next_deadline - time.monotonic()
                if sleep_for > 0:
                    time.sleep(sleep_for)

        # Log ApacheBench summary if flashcrowd ran
        for hname, ab_p in ab_procs:
            if ab_p.poll() is not None and ab_p.stdout is not None:
                output = ab_p.stdout.read()
                for line in output.splitlines():
                    if any(k in line for k in ("Complete requests:", "Failed requests:", "Requests per second:")):
                        print(f"[ab:{hname}] {line.strip()}")

        print(f"[run_experiments] Saved results to {csv_path}")

    finally:
        print("[run_experiments] Cleaning up processes and topology...")
        for label, proc in workload_procs:
            _stop_process(proc, label=label)
        _stop_process(http_proc, label="h1-http-server")
        if net is not None:
            try:
                net.stop()
            except Exception as exc:
                print(f"[run_experiments] Warning during net.stop(): {exc}")
        if pox_proc is not None:
            _stop_process(pox_proc, label="pox-controller")
        if pox_log_file is not None:
            try:
                pox_log_file.close()
            except Exception:
                pass
        print("[run_experiments] Cleanup complete.")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Run SDN TCP SYN flood defense benchmarks with Mininet + POX."
    )
    parser.add_argument(
        "--mode",
        required=True,
        choices=["adaptsyn", "sfdam", "nodefense"],
        help="Controller defense mode.",
    )
    parser.add_argument(
        "--test",
        required=True,
        choices=["spoofed", "botnet", "flashcrowd"],
        help="Traffic/attack scenario to execute.",
    )
    parser.add_argument(
        "--duration",
        type=int,
        default=TEST_DURATION_SEC,
        help="Test duration in seconds (default: 60).",
    )
    parser.add_argument(
        "--external-pox",
        action="store_true",
        help="Attach to an already running POX instance instead of launching one.",
    )
    return parser.parse_args()


def main():
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    args = parse_args()
    if os.geteuid() != 0:
        print("Error: Mininet/OVS experiments must be run as root (use sudo).", file=sys.stderr)
        sys.exit(1)

    run_experiment(
        mode=args.mode,
        test_name=args.test,
        external_pox=args.external_pox,
        duration=args.duration,
    )


if __name__ == "__main__":
    main()

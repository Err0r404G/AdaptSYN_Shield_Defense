#!/usr/bin/env python3
"""
Simplified SF-DaM Baseline Controller for POX (OpenFlow 1.0).

Symlink into ~/pox/ext/sfdam_baseline.py and launch with:
    python3 ~/pox/pox.py sfdam_baseline

Characteristics (for fair comparison against AdaptSYN-Shield):
  - Standard L2 learning switch.
  - Fixed TCP SYN threshold K = 20 per 1-second window (no adaptive EWMA,
    no Trust Token, no micro-probation).
  - NO whitelist-first anti-TCAM-bloat rule: installs per-spoofed-IP DROP rules
    (dl_type=0x0800, nw_proto=6, nw_src=<ip>, idle_timeout=60) directly in the
    switch flow table.
  - Periodic active OpenFlow polling: sends ofp_flow_stats_request to all
    connected switches every 2 seconds.

Telemetry CSV (logged every 1 second):
  ~/sdn_project/results/controller_sfdam.csv
  Columns: timestamp,packet_in_per_sec,cpu_percent,blocked_ips,false_positives_count
"""

import csv
import os
import time
from collections import defaultdict

import psutil

from pox.core import core
import pox.openflow.libopenflow_01 as of
from pox.lib.addresses import IPAddr
from pox.lib.packet.ethernet import ethernet
from pox.lib.packet.ipv4 import ipv4
from pox.lib.recoco import Timer
from pox.lib.util import dpid_to_str

log = core.getLogger("sfdam_baseline")

RESULTS_DIR = os.path.expanduser("~/sdn_project/results")
CSV_PATH = os.path.join(RESULTS_DIR, "controller_sfdam.csv")

# OpenFlow rule priorities
PRIO_DROP_IP = 300
PRIO_FASTPATH_FWD = 200
PRIO_L2_NON_TCP = 100

# Baseline SF-DaM parameters
FIXED_SYN_THRESHOLD_K = 20
DROP_IDLE_TIMEOUT = 60
FLOW_STATS_POLL_INTERVAL = 2.0  # seconds

# Used STRICTLY for telemetry false_positives_count logging (never by defense logic).
_TELEMETRY_LEGIT_IPS = frozenset(f"10.0.0.{i}" for i in range(1, 10))


def _is_pure_syn(tcp_pkt):
    return bool(tcp_pkt.SYN) and not bool(tcp_pkt.ACK)


def _is_syn_ack(tcp_pkt):
    return bool(tcp_pkt.SYN) and bool(tcp_pkt.ACK)


def _is_ack_only(tcp_pkt):
    return bool(tcp_pkt.ACK) and not bool(tcp_pkt.SYN) and not bool(tcp_pkt.FIN) and not bool(tcp_pkt.RST)


class SFDaMBaseline:
    def __init__(self):
        self.connections = {}                 # dpid -> Connection
        self.mac_to_port = defaultdict(dict)  # dpid -> {EthAddr: port}
        self.seen_macs = defaultdict(set)     # (dpid, in_port) -> {mac_str}
        self.ip_home_port = {}                # ip_str -> (dpid, in_port)
        self.bound_mac_ip = {}                # (dpid, in_port) -> {(mac_str, ip_str)}

        # Per-1s SYN tracking (fixed K = 20, no EWMA, no Trust Token)
        self.ip_syn_counts = defaultdict(int)      # ip_str -> SYNs in current 1s window
        self.port_syn_counts = defaultdict(int)    # (dpid, in_port) -> total SYNs in current 1s window

        # Blocked source IPs: ip_str -> {"dpid": dpid, "expires": ts, "active": bool}
        self.blocked_ips = {}

        # Flow stats polling metadata
        self.last_flow_stats_count = 0
        self.stats_requests_sent = 0

        # Telemetry
        self.packet_in_count = 0
        self.proc = psutil.Process(os.getpid())
        self.proc.cpu_percent(interval=None)  # prime baseline

        os.makedirs(RESULTS_DIR, exist_ok=True)
        self._csv_file = open(CSV_PATH, "w", newline="")
        self._csv_writer = csv.writer(self._csv_file)
        self._csv_writer.writerow([
            "timestamp",
            "packet_in_per_sec",
            "cpu_percent",
            "blocked_ips",
            "false_positives_count",
        ])
        self._csv_file.flush()

        core.openflow.addListeners(self)
        self._tick_timer = Timer(1.0, self._on_tick, recurring=True)
        self._poll_timer = Timer(FLOW_STATS_POLL_INTERVAL, self._poll_flow_stats, recurring=True)
        log.info("SF-DaM Baseline started (K=%d, poll=%.1fs, CSV: %s)",
                 FIXED_SYN_THRESHOLD_K, FLOW_STATS_POLL_INTERVAL, CSV_PATH)

    # ------------------------------------------------------------------
    # OpenFlow lifecycle & active polling
    # ------------------------------------------------------------------
    def _handle_ConnectionUp(self, event):
        self.connections[event.dpid] = event.connection
        log.info("Switch connected: %s", dpid_to_str(event.dpid))

    def _handle_ConnectionDown(self, event):
        self.connections.pop(event.dpid, None)
        log.info("Switch disconnected: %s", dpid_to_str(event.dpid))

    def _poll_flow_stats(self):
        """Actively poll ofp_flow_stats_request from every switch every 2 seconds."""
        for dpid, conn in list(self.connections.items()):
            try:
                req = of.ofp_stats_request(body=of.ofp_flow_stats_request())
                conn.send(req)
                self.stats_requests_sent += 1
            except Exception as exc:
                log.debug("Failed to poll flow stats from %s: %s", dpid_to_str(dpid), exc)

    def _handle_FlowStatsReceived(self, event):
        """Process switch flow stats reply (baseline polling overhead)."""
        self.last_flow_stats_count = len(event.stats)
        for stat in event.stats:
            # Inspect packet counts from flow stats (representative SF-DaM check)
            if (
                stat.match.dl_type == 0x0800
                and stat.match.nw_proto == 6
                and stat.match.nw_src is not None
                and stat.duration_sec > 0
            ):
                pps = stat.packet_count / float(stat.duration_sec)
                if pps > FIXED_SYN_THRESHOLD_K and len(stat.actions) > 0:
                    src_ip = str(stat.match.nw_src)
                    # Note: naive flow-rate check without handshake verification
                    if src_ip not in self.blocked_ips:
                        home = self.ip_home_port.get(src_ip)
                        target_dpid = home[0] if home else event.dpid
                        self._install_ip_drop(target_dpid, src_ip, time.monotonic())

    def _handle_FlowRemoved(self, event):
        match = event.ofp.match
        if event.ofp.priority == PRIO_DROP_IP and match.nw_src is not None:
            ip_str = str(match.nw_src)
            info = self.blocked_ips.get(ip_str)
            if info and info["dpid"] == event.dpid:
                info["active"] = False

    # ------------------------------------------------------------------
    # Forwarding & per-IP DROP rule installation (NO whitelist-first)
    # ------------------------------------------------------------------
    def _packet_out(self, event, out_port):
        msg = of.ofp_packet_out()
        if event.ofp.buffer_id is not None and event.ofp.buffer_id != -1:
            msg.buffer_id = event.ofp.buffer_id
        else:
            msg.data = event.ofp.data
        msg.in_port = event.port
        msg.actions.append(of.ofp_action_output(port=out_port))
        event.connection.send(msg)

    def _forward_l2(self, event, packet, install_fastpath=False, idle_timeout=30):
        dpid = event.dpid
        dst_mac = packet.dst
        in_port = event.port

        if dst_mac.is_multicast:
            self._packet_out(event, of.OFPP_FLOOD)
            return

        out_port = self.mac_to_port[dpid].get(dst_mac)
        if out_port is None:
            self._packet_out(event, of.OFPP_FLOOD)
            return

        if out_port == in_port:
            return

        if install_fastpath:
            fm = of.ofp_flow_mod()
            fm.match = of.ofp_match.from_packet(packet, in_port)
            fm.priority = PRIO_FASTPATH_FWD if packet.type == ethernet.IP_TYPE else PRIO_L2_NON_TCP
            fm.idle_timeout = idle_timeout
            fm.hard_timeout = 0
            fm.actions.append(of.ofp_action_output(port=out_port))
            if event.ofp.buffer_id is not None and event.ofp.buffer_id != -1:
                fm.buffer_id = event.ofp.buffer_id
                event.connection.send(fm)
                return
            event.connection.send(fm)

        self._packet_out(event, out_port)

    def _install_ip_drop(self, dpid, src_ip, now):
        """Install a per-source-IP DROP rule (no whitelist-first consolidation)."""
        existing = self.blocked_ips.get(src_ip)
        if existing and existing.get("active"):
            return

        conn = self.connections.get(dpid)
        if conn is None:
            return

        fm = of.ofp_flow_mod()
        fm.priority = PRIO_DROP_IP
        fm.idle_timeout = DROP_IDLE_TIMEOUT
        fm.hard_timeout = 0
        fm.flags = of.OFPFF_SEND_FLOW_REM
        fm.match.dl_type = 0x0800
        fm.match.nw_proto = 6
        fm.match.nw_src = IPAddr(src_ip)
        # Empty actions list = DROP
        conn.send(fm)

        self.blocked_ips[src_ip] = {
            "dpid": dpid,
            "expires": now + DROP_IDLE_TIMEOUT,
            "active": True,
        }

    # ------------------------------------------------------------------
    # Packet-In handler
    # ------------------------------------------------------------------
    def _is_access_port(self, dpid, in_port):
        return len(self.seen_macs[(dpid, in_port)]) <= 1

    def _record_arp_or_benign(self, dpid, in_port, mac_str, ip_str):
        if ip_str in ("0.0.0.0", "255.255.255.255"):
            return
        port_key = (dpid, in_port)
        self.seen_macs[port_key].add(mac_str)
        if self._is_access_port(dpid, in_port):
            self.bound_mac_ip.setdefault(port_key, set()).add((mac_str, ip_str))
            self.ip_home_port.setdefault(ip_str, port_key)
        else:
            self.bound_mac_ip.pop(port_key, None)

    def _handle_PacketIn(self, event):
        self.packet_in_count += 1
        packet = event.parsed
        if not packet or not packet.parsed:
            return

        dpid = event.dpid
        in_port = event.port
        src_mac = str(packet.src)
        now = time.monotonic()

        if not packet.src.is_multicast:
            self.mac_to_port[dpid][packet.src] = in_port

        # ARP learning
        if packet.type == ethernet.ARP_TYPE:
            arp_pkt = packet.find("arp")
            if arp_pkt and arp_pkt.protosrc is not None:
                self._record_arp_or_benign(dpid, in_port, str(arp_pkt.hwsrc), str(arp_pkt.protosrc))
            self._forward_l2(event, packet, install_fastpath=False)
            return

        if packet.type != ethernet.IP_TYPE:
            self._forward_l2(event, packet, install_fastpath=True, idle_timeout=30)
            return

        ip_pkt = packet.find("ipv4")
        if ip_pkt is None:
            self._forward_l2(event, packet, install_fastpath=False)
            return

        src_ip = str(ip_pkt.srcip)

        if ip_pkt.protocol != ipv4.TCP_PROTOCOL:
            self._record_arp_or_benign(dpid, in_port, src_mac, src_ip)
            self._forward_l2(event, packet, install_fastpath=True, idle_timeout=30)
            return

        tcp_pkt = ip_pkt.find("tcp")
        if tcp_pkt is None:
            self._forward_l2(event, packet, install_fastpath=False)
            return

        # Drop if already blocked
        blk = self.blocked_ips.get(src_ip)
        if blk and blk.get("active") and now < blk["expires"]:
            return

        # Pure TCP SYN monitoring (fixed K=20, per-IP drop rules)
        if _is_pure_syn(tcp_pkt):
            port_key = (dpid, in_port)
            # Only count once at edge/access port when possible
            home = self.ip_home_port.get(src_ip)
            is_edge = (home == port_key) or (home is None and self._is_access_port(dpid, in_port))

            if is_edge:
                self.ip_syn_counts[src_ip] += 1
                self.port_syn_counts[port_key] += 1

                # Per-IP threshold exceeded (fixed K=20, no handshake grace period)
                if self.ip_syn_counts[src_ip] > FIXED_SYN_THRESHOLD_K:
                    self._install_ip_drop(dpid, src_ip, now)
                    return

                # Aggregate port SYN flood (e.g., spoofed --rand-source flood):
                # Install per-spoofed-IP DROP rule for every unregistered source IP
                if self.port_syn_counts[port_key] > FIXED_SYN_THRESHOLD_K:
                    known_bindings = self.bound_mac_ip.get(port_key, set())
                    if (src_mac, src_ip) not in known_bindings:
                        self._install_ip_drop(dpid, src_ip, now)
                        return

            self._forward_l2(event, packet, install_fastpath=False)
            return

        # Non-SYN TCP packets: install exact-match forwarding rule on established ACKs
        if _is_syn_ack(tcp_pkt):
            self._forward_l2(event, packet, install_fastpath=False)
            return

        if _is_ack_only(tcp_pkt):
            self._forward_l2(event, packet, install_fastpath=True, idle_timeout=15)
            return

        self._forward_l2(event, packet, install_fastpath=False)

    # ------------------------------------------------------------------
    # 1-second telemetry logger
    # ------------------------------------------------------------------
    def _on_tick(self):
        now = time.monotonic()

        # Expire inactive block records
        for ip_str, info in list(self.blocked_ips.items()):
            if info.get("active") and now >= info["expires"]:
                info["active"] = False

        pkt_in_sec = self.packet_in_count
        self.packet_in_count = 0
        self.ip_syn_counts.clear()
        self.port_syn_counts.clear()

        cpu_pct = self.proc.cpu_percent(interval=None)
        active_blocked = [ip for ip, info in self.blocked_ips.items() if info.get("active")]
        blocked_count = len(active_blocked)
        fp_count = sum(1 for ip in active_blocked if ip in _TELEMETRY_LEGIT_IPS)

        self._csv_writer.writerow([
            f"{time.time():.3f}",
            pkt_in_sec,
            f"{cpu_pct:.2f}",
            blocked_count,
            fp_count,
        ])
        self._csv_file.flush()

    def close(self):
        if self._csv_file and not self._csv_file.closed:
            self._csv_file.flush()
            self._csv_file.close()


_instance = None


def launch():
    global _instance
    _instance = SFDaMBaseline()

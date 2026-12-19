#!/usr/bin/env python3
"""
AdaptSYN-Shield: Three-Phase Adaptive TCP SYN Flood Defense for POX (OpenFlow 1.0).

Symlink into ~/pox/ext/adaptsyn_shield.py and launch with:
    python3 ~/pox/pox.py adaptsyn_shield

Phases:
  1. Whitelist-First Anti-TCAM-Bloat Spoof Shield:
     Dynamically binds (dpid, in_port, src_mac, src_ip) from ARP and benign traffic.
     If an edge ingress port sends >5 spoofed TCP SYNs in 1 second, installs ONLY 2
     OpenFlow rules on that port:
       - Priority 350: ALLOW registered legitimate (in_port, dl_src, nw_src) tuple(s)
       - Priority 300: DROP all other TCP traffic on that in_port (idle_timeout=60)
     (Note: OpenFlow 1.0 cannot match TCP flags directly, so the Priority 300 rule
     matches dl_type=0x0800, nw_proto=6 on that in_port.)

  2. Adaptive EWMA Rate Monitor:
     Tracks per-host TCP SYN rate in a 1-second window and maintains an adaptive
     baseline threshold K_t = max(15, mu + 3 * sigma) updated from benign windows.
     Normal hosts (rate <= K_t) are forwarded immediately.

  3. Zero-Polling Passive Handshake + 2s Micro-Probation + Trust Token:
     Never polls switch flow stats (no ofp_flow_stats_request). For escalated hosts
     (rate > K_t), passively counts SYNs and completed final ACKs to compute
     gamma = ACKs / SYNs:
       - gamma >= 0.30: forward and grant a 10s Trust Token.
       - gamma < 0.30: hold in 2s micro-probation (1 extra 2s window); if still
         < 0.30, install flow-granular TCAM DROP matching (in_port, src_mac, src_ip)
         with graduated idle_timeout (30s -> 60s -> 120s).

Telemetry CSV (logged every 1 second):
  ~/sdn_project/results/controller_adaptsyn.csv
  Columns: timestamp,packet_in_per_sec,cpu_percent,blocked_ips,false_positives_count
"""

import csv
import math
import os
import time
from collections import defaultdict

import psutil

from pox.core import core
import pox.openflow.libopenflow_01 as of
from pox.lib.addresses import EthAddr, IPAddr
from pox.lib.packet.arp import arp
from pox.lib.packet.ethernet import ethernet
from pox.lib.packet.ipv4 import ipv4
from pox.lib.packet.tcp import tcp
from pox.lib.recoco import Timer
from pox.lib.util import dpid_to_str

log = core.getLogger("adaptsyn_shield")

RESULTS_DIR = os.path.expanduser("~/sdn_project/results")
CSV_PATH = os.path.join(RESULTS_DIR, "controller_adaptsyn.csv")

# OpenFlow rule priorities
PRIO_HOST_DROP = 400
PRIO_WHITELIST_ALLOW = 350
PRIO_PORT_SPOOF_DROP = 300
PRIO_FASTPATH_FWD = 200
PRIO_L2_NON_TCP = 100

# Defense parameters
SPOOF_SYN_THRESHOLD = 5         # >5 spoofed SYNs / 1s on an edge port
SPOOF_DROP_IDLE_TIMEOUT = 60    # seconds
EWMA_ALPHA = 0.2
MIN_THRESHOLD_K = 15.0
GAMMA_THRESHOLD = 0.30
TRUST_TOKEN_SEC = 10.0
PROBATION_SEC = 2.0
GRADUATED_TIMEOUTS = (30, 60, 120)
FASTPATH_IDLE_TIMEOUT = 15

# Used STRICTLY for telemetry false_positives_count logging (never by defense logic).
_TELEMETRY_LEGIT_IPS = frozenset(f"10.0.0.{i}" for i in range(1, 10))


def _is_pure_syn(tcp_pkt):
    return bool(tcp_pkt.SYN) and not bool(tcp_pkt.ACK)


def _is_syn_ack(tcp_pkt):
    return bool(tcp_pkt.SYN) and bool(tcp_pkt.ACK)


def _is_ack_only(tcp_pkt):
    return bool(tcp_pkt.ACK) and not bool(tcp_pkt.SYN) and not bool(tcp_pkt.FIN) and not bool(tcp_pkt.RST)


class AdaptSYNShield:
    def __init__(self):
        self.connections = {}          # dpid -> Connection
        self.mac_to_port = defaultdict(dict)  # dpid -> {EthAddr: port}

        # Phase 1: Dynamic host binding & anti-TCAM-bloat spoof shield
        self.bindings = defaultdict(set)      # (dpid, in_port) -> {(mac_str, ip_str)}
        self.seen_macs = defaultdict(set)     # (dpid, in_port) -> {mac_str}
        self.host_home_port = {}              # (mac_str, ip_str) -> (dpid, in_port)
        self.ip_to_mac = {}                   # ip_str -> mac_str
        self.spoof_syn_counts = defaultdict(int)  # (dpid, in_port) -> count in current 1s window
        self.shielded_ports = set()           # {(dpid, in_port)}
        self.port_whitelist_rules = defaultdict(set)  # (dpid, in_port) -> {(mac_str, ip_str)}

        # Phase 2: Adaptive EWMA rate monitor (per host identity: (mac_str, ip_str))
        self.ewma_mu = 5.0
        self.ewma_var = 4.0
        self.threshold_k = MIN_THRESHOLD_K
        self.syn_counts = defaultdict(int)    # host_key -> SYNs in current 1s window
        self.ack_counts = defaultdict(int)    # host_key -> completed final ACKs in current 1s window

        # Track pending 3-way handshakes so each completed handshake counts once
        # key: (src_ip, src_port, dst_ip, dst_port) -> (host_key, timestamp)
        self.pending_handshakes = {}

        # Phase 3: Probation, Trust Tokens, and graduated blocking
        # host_key -> {"started": ts, "expires": ts, "syns": int, "acks": int}
        self.probation = {}
        # host_key -> expiry timestamp
        self.trust_tokens = {}
        # host_key -> {"offenses": int, "timeout": int, "expires": ts, "dpid": dpid, "in_port": port}
        self.blocked_hosts = {}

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
        self._timer = Timer(1.0, self._on_tick, recurring=True)
        log.info("AdaptSYN-Shield started (CSV: %s)", CSV_PATH)

    # ------------------------------------------------------------------
    # OpenFlow lifecycle
    # ------------------------------------------------------------------
    def _handle_ConnectionUp(self, event):
        self.connections[event.dpid] = event.connection
        log.info("Switch connected: %s", dpid_to_str(event.dpid))

    def _handle_ConnectionDown(self, event):
        self.connections.pop(event.dpid, None)
        # Clear switch-scoped port shields
        self.shielded_ports = {p for p in self.shielded_ports if p[0] != event.dpid}
        log.info("Switch disconnected: %s", dpid_to_str(event.dpid))

    def _handle_FlowRemoved(self, event):
        dpid = event.dpid
        match = event.ofp.match
        prio = event.ofp.priority

        if prio == PRIO_PORT_SPOOF_DROP and match.in_port is not None:
            port_key = (dpid, match.in_port)
            if port_key in self.shielded_ports:
                self.shielded_ports.discard(port_key)
                self._remove_whitelist_rules(dpid, match.in_port)
                log.info(
                    "Phase 1 shield expired on %s port %s; whitelist cleaned up.",
                    dpid_to_str(dpid), match.in_port,
                )

        elif prio == PRIO_HOST_DROP and match.dl_src and match.nw_src:
            host_key = (str(match.dl_src), str(match.nw_src))
            info = self.blocked_hosts.get(host_key)
            if info and info["dpid"] == dpid and info["in_port"] == match.in_port:
                info["active"] = False
                log.info(
                    "Phase 3 host block expired for %s on %s port %s.",
                    host_key, dpid_to_str(dpid), match.in_port,
                )

    # ------------------------------------------------------------------
    # Rule installation helpers
    # ------------------------------------------------------------------
    def _send_mod(self, dpid, msg):
        conn = self.connections.get(dpid)
        if conn is not None:
            conn.send(msg)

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
            # Drop loop-back / same-port hairpins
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

    def _install_phase1_shield(self, dpid, in_port):
        """Install ONLY 2 OpenFlow rules per shielded access port:
           - Priority 350: ALLOW registered legitimate (in_port, mac, ip) -> CONTROLLER
           - Priority 300: DROP all other TCP on in_port (idle_timeout=60)
        """
        port_key = (dpid, in_port)
        if port_key in self.shielded_ports:
            return

        legit_tuples = list(self.bindings.get(port_key, set()))

        # Priority 350 ALLOW rule for registered legitimate host tuple(s) on this port
        for mac_str, ip_str in legit_tuples:
            allow_fm = of.ofp_flow_mod()
            allow_fm.priority = PRIO_WHITELIST_ALLOW
            allow_fm.idle_timeout = 0
            allow_fm.hard_timeout = 0
            allow_fm.match.in_port = in_port
            allow_fm.match.dl_type = 0x0800
            allow_fm.match.nw_proto = 6
            allow_fm.match.dl_src = EthAddr(mac_str)
            allow_fm.match.nw_src = IPAddr(ip_str)
            allow_fm.actions.append(of.ofp_action_output(port=of.OFPP_CONTROLLER))
            self._send_mod(dpid, allow_fm)
            self.port_whitelist_rules[port_key].add((mac_str, ip_str))

        # Priority 300 DROP rule for all other TCP traffic on that in_port
        drop_fm = of.ofp_flow_mod()
        drop_fm.priority = PRIO_PORT_SPOOF_DROP
        drop_fm.idle_timeout = SPOOF_DROP_IDLE_TIMEOUT
        drop_fm.hard_timeout = 0
        drop_fm.flags = of.OFPFF_SEND_FLOW_REM
        drop_fm.match.in_port = in_port
        drop_fm.match.dl_type = 0x0800
        drop_fm.match.nw_proto = 6
        # Empty actions list = DROP in OpenFlow 1.0
        self._send_mod(dpid, drop_fm)

        self.shielded_ports.add(port_key)
        log.warning(
            "Phase 1 Whitelist-First Shield ACTIVE on %s port %s "
            "(allowed=%d, drop_prio=%d, idle_timeout=%ds)",
            dpid_to_str(dpid), in_port, len(legit_tuples),
            PRIO_PORT_SPOOF_DROP, SPOOF_DROP_IDLE_TIMEOUT,
        )

    def _remove_whitelist_rules(self, dpid, in_port):
        port_key = (dpid, in_port)
        tuples = self.port_whitelist_rules.pop(port_key, set())
        for mac_str, ip_str in tuples:
            del_fm = of.ofp_flow_mod(command=of.OFPFC_DELETE_STRICT)
            del_fm.priority = PRIO_WHITELIST_ALLOW
            del_fm.match.in_port = in_port
            del_fm.match.dl_type = 0x0800
            del_fm.match.nw_proto = 6
            del_fm.match.dl_src = EthAddr(mac_str)
            del_fm.match.nw_src = IPAddr(ip_str)
            self._send_mod(dpid, del_fm)

    def _install_host_drop(self, host_key, now):
        mac_str, ip_str = host_key
        home = self.host_home_port.get(host_key)
        if home is None:
            return
        dpid, in_port = home

        prev = self.blocked_hosts.get(host_key)
        offenses = (prev["offenses"] + 1) if prev else 1
        idx = min(offenses - 1, len(GRADUATED_TIMEOUTS) - 1)
        timeout = GRADUATED_TIMEOUTS[idx]

        fm = of.ofp_flow_mod()
        fm.priority = PRIO_HOST_DROP
        fm.idle_timeout = timeout
        fm.hard_timeout = 0
        fm.flags = of.OFPFF_SEND_FLOW_REM
        fm.match.in_port = in_port
        fm.match.dl_type = 0x0800
        fm.match.nw_proto = 6
        fm.match.dl_src = EthAddr(mac_str)
        fm.match.nw_src = IPAddr(ip_str)
        # Empty actions list = DROP
        self._send_mod(dpid, fm)

        self.blocked_hosts[host_key] = {
            "offenses": offenses,
            "timeout": timeout,
            "expires": now + timeout,
            "dpid": dpid,
            "in_port": in_port,
            "active": True,
        }
        log.warning(
            "Phase 3 Host DROP installed for %s on %s port %s "
            "(offense=%d, idle_timeout=%ds)",
            host_key, dpid_to_str(dpid), in_port, offenses, timeout,
        )

    # ------------------------------------------------------------------
    # Dynamic host binding helper
    # ------------------------------------------------------------------
    def _is_access_port(self, dpid, in_port):
        """A port that has observed <=1 distinct source MAC is an edge/access port."""
        return len(self.seen_macs[(dpid, in_port)]) <= 1

    def _register_binding(self, dpid, in_port, mac_str, ip_str):
        if ip_str == "0.0.0.0" or ip_str == "255.255.255.255":
            return
        port_key = (dpid, in_port)
        self.seen_macs[port_key].add(mac_str)

        # Only bind home port on access ports (never on inter-switch trunk ports).
        # Use first-seen edge port so downstream switches (s1/s2) never overwrite edge (s4).
        if self._is_access_port(dpid, in_port):
            host_key = (mac_str, ip_str)
            self.bindings[port_key].add(host_key)
            self.host_home_port.setdefault(host_key, port_key)
            self.ip_to_mac.setdefault(ip_str, mac_str)
        else:
            # Port became a trunk port; clear single-host bindings on this port
            self.bindings.pop(port_key, None)
            stale_hosts = [hk for hk, pk in self.host_home_port.items() if pk == port_key]
            for hk in stale_hosts:
                self.host_home_port.pop(hk, None)

    def _is_spoofed_syn(self, dpid, in_port, mac_str, ip_str):
        port_key = (dpid, in_port)
        # Do not trigger single-host port lock on inter-switch trunk ports
        if not self._is_access_port(dpid, in_port):
            return False

        # If this port already has registered legitimate binding(s), any other
        # (mac, ip) tuple arriving on it is spoofed.
        port_bindings = self.bindings.get(port_key)
        if port_bindings:
            return (mac_str, ip_str) not in port_bindings

        # If this IP is already legitimately bound to another MAC elsewhere, spoofed.
        known_mac = self.ip_to_mac.get(ip_str)
        if known_mac is not None and known_mac != mac_str:
            return True

        return False

    # ------------------------------------------------------------------
    # Packet-In handler
    # ------------------------------------------------------------------
    def _handle_PacketIn(self, event):
        self.packet_in_count += 1
        packet = event.parsed
        if not packet or not packet.parsed:
            return

        dpid = event.dpid
        in_port = event.port
        src_mac = str(packet.src)
        now = time.monotonic()

        # L2 learning (ignore multicast sources)
        if not packet.src.is_multicast:
            self.mac_to_port[dpid][packet.src] = in_port

        # Handle ARP: learn bindings dynamically & keep ARP on controller path
        if packet.type == ethernet.ARP_TYPE:
            arp_pkt = packet.find("arp")
            if arp_pkt and arp_pkt.protosrc is not None:
                self._register_binding(dpid, in_port, str(arp_pkt.hwsrc), str(arp_pkt.protosrc))
            self._forward_l2(event, packet, install_fastpath=False)
            return

        # Non-IP traffic: standard L2 learning flow
        if packet.type != ethernet.IP_TYPE:
            self._forward_l2(event, packet, install_fastpath=True, idle_timeout=30)
            return

        ip_pkt = packet.find("ipv4")
        if ip_pkt is None:
            self._forward_l2(event, packet, install_fastpath=False)
            return

        src_ip = str(ip_pkt.srcip)
        dst_ip = str(ip_pkt.dstip)

        # Non-TCP IPv4 (e.g., ICMP ping, UDP): learn binding & install L2 flow
        if ip_pkt.protocol != ipv4.TCP_PROTOCOL:
            self._register_binding(dpid, in_port, src_mac, src_ip)
            self._forward_l2(event, packet, install_fastpath=True, idle_timeout=30)
            return

        tcp_pkt = ip_pkt.find("tcp")
        if tcp_pkt is None:
            self._forward_l2(event, packet, install_fastpath=False)
            return

        # ---- TCP inspection (Phases 1, 2, 3) ----
        host_key = (src_mac, src_ip)
        is_edge_ingress = (self.host_home_port.get(host_key) == (dpid, in_port))

        # Phase 1: Spoofed TCP SYN check
        if _is_pure_syn(tcp_pkt):
            if self._is_spoofed_syn(dpid, in_port, src_mac, src_ip):
                port_key = (dpid, in_port)
                self.spoof_syn_counts[port_key] += 1
                if self.spoof_syn_counts[port_key] > SPOOF_SYN_THRESHOLD:
                    self._install_phase1_shield(dpid, in_port)
                # Drop the spoofed SYN immediately
                return

            # If this host isn't known on any edge port yet and this is an access port,
            # register it only if no binding exists on this port yet.
            if host_key not in self.host_home_port and self._is_access_port(dpid, in_port):
                if not self.bindings.get((dpid, in_port)):
                    self._register_binding(dpid, in_port, src_mac, src_ip)
                    is_edge_ingress = True

            # Software guard if host is currently hard-blocked
            blk = self.blocked_hosts.get(host_key)
            if blk and blk.get("active") and now < blk["expires"]:
                return

            # Count SYN exactly once (at its edge ingress port)
            if is_edge_ingress:
                self.syn_counts[host_key] += 1
                flow_key = (src_ip, tcp_pkt.srcport, dst_ip, tcp_pkt.dstport)
                self.pending_handshakes[flow_key] = (host_key, now)
                prob = self.probation.get(host_key)
                if prob is not None:
                    prob["syns"] += 1

            # Forward SYN via PacketOut (do NOT install fast-path yet so we see final ACK)
            self._forward_l2(event, packet, install_fastpath=False)
            return

        # SYN-ACK (server -> client): forward via PacketOut so client's final ACK hits controller
        if _is_syn_ack(tcp_pkt):
            self._forward_l2(event, packet, install_fastpath=False)
            return

        # ACK (final ACK of 3-way handshake or established data ACK)
        if _is_ack_only(tcp_pkt):
            flow_key = (src_ip, tcp_pkt.srcport, dst_ip, tcp_pkt.dstport)
            pending = self.pending_handshakes.pop(flow_key, None)
            if pending is not None:
                p_host_key, _ = pending
                # Count completed handshake ACK once per SYN
                self.ack_counts[p_host_key] += 1
                prob = self.probation.get(p_host_key)
                if prob is not None:
                    prob["acks"] += 1
                # Completed handshake -> safe to install exact-match fast-path flow
                self._forward_l2(event, packet, install_fastpath=True, idle_timeout=FASTPATH_IDLE_TIMEOUT)
                return

            # Data/subsequent ACK for an established flow: install fast-path flow
            self._forward_l2(event, packet, install_fastpath=True, idle_timeout=FASTPATH_IDLE_TIMEOUT)
            return

        # FIN / RST / other TCP flags: forward without polluting handshake counters
        self._forward_l2(event, packet, install_fastpath=False)

    # ------------------------------------------------------------------
    # 1-second control loop & telemetry logger
    # ------------------------------------------------------------------
    def _update_ewma(self, rate):
        diff = rate - self.ewma_mu
        self.ewma_mu = (1.0 - EWMA_ALPHA) * self.ewma_mu + EWMA_ALPHA * rate
        self.ewma_var = (1.0 - EWMA_ALPHA) * (self.ewma_var + EWMA_ALPHA * (diff ** 2))
        sigma = math.sqrt(max(self.ewma_var, 0.0))
        self.threshold_k = max(MIN_THRESHOLD_K, self.ewma_mu + 3.0 * sigma)

    def _on_tick(self):
        now = time.monotonic()

        # Expire stale pending handshakes (>10s)
        stale_keys = [k for k, (_, ts) in self.pending_handshakes.items() if now - ts > 10.0]
        for k in stale_keys:
            self.pending_handshakes.pop(k, None)

        # Expire Trust Tokens
        expired_tokens = [hk for hk, exp in self.trust_tokens.items() if now >= exp]
        for hk in expired_tokens:
            self.trust_tokens.pop(hk, None)

        # Expire inactive block entries
        for hk, info in list(self.blocked_hosts.items()):
            if info.get("active") and now >= info["expires"]:
                info["active"] = False

        # Snapshot and reset per-second counters
        pkt_in_sec = self.packet_in_count
        self.packet_in_count = 0
        self.spoof_syn_counts.clear()

        syn_snapshot = dict(self.syn_counts)
        ack_snapshot = dict(self.ack_counts)
        self.syn_counts.clear()
        self.ack_counts.clear()

        # Phase 2 & Phase 3 evaluation
        all_hosts = set(syn_snapshot.keys()) | set(ack_snapshot.keys()) | set(self.probation.keys())
        for host_key in all_hosts:
            syns = syn_snapshot.get(host_key, 0)
            acks = ack_snapshot.get(host_key, 0)

            # Skip already hard-blocked hosts
            blk = self.blocked_hosts.get(host_key)
            if blk and blk.get("active"):
                continue

            # If host holds an active Trust Token, allow & do not escalate
            if host_key in self.trust_tokens:
                if syns > 0 and (acks / float(syns)) >= GAMMA_THRESHOLD:
                    self._update_ewma(float(syns))
                continue

            # Hosts currently in 2s micro-probation
            if host_key in self.probation:
                prob = self.probation[host_key]
                if now >= prob["expires"]:
                    total_syns = max(prob["syns"], 1)
                    total_acks = prob["acks"]
                    gamma = total_acks / float(total_syns)
                    self.probation.pop(host_key, None)

                    if gamma >= GAMMA_THRESHOLD:
                        self.trust_tokens[host_key] = now + TRUST_TOKEN_SEC
                        log.info(
                            "Phase 3 Probation PASSED for %s (gamma=%.2f >= %.2f); "
                            "granted %.0fs Trust Token.",
                            host_key, gamma, GAMMA_THRESHOLD, TRUST_TOKEN_SEC,
                        )
                    else:
                        self._install_host_drop(host_key, now)
                continue

            # Phase 2: Compare SYN rate against adaptive EWMA threshold K_t
            if syns <= self.threshold_k:
                # Benign window -> update EWMA baseline
                if syns > 0:
                    self._update_ewma(float(syns))
            else:
                # Escalate to Phase 3: passive handshake completion ratio
                gamma = acks / float(max(syns, 1))
                if gamma >= GAMMA_THRESHOLD:
                    self.trust_tokens[host_key] = now + TRUST_TOKEN_SEC
                    log.info(
                        "Phase 3 Escalated %s verified benign (rate=%d > K=%.1f, "
                        "gamma=%.2f); granted %.0fs Trust Token.",
                        host_key, syns, self.threshold_k, gamma, TRUST_TOKEN_SEC,
                    )
                else:
                    # Enter 2s micro-probation (1 extra 2s window)
                    self.probation[host_key] = {
                        "started": now,
                        "expires": now + PROBATION_SEC,
                        "syns": syns,
                        "acks": acks,
                    }
                    log.info(
                        "Phase 3 Host %s entered %.0fs micro-probation "
                        "(rate=%d > K=%.1f, gamma=%.2f).",
                        host_key, PROBATION_SEC, syns, self.threshold_k, gamma,
                    )

        # Compute telemetry metrics
        cpu_pct = self.proc.cpu_percent(interval=None)
        active_blocked_ips = {
            hk[1] for hk, info in self.blocked_hosts.items() if info.get("active")
        }
        blocked_count = len(active_blocked_ips)
        fp_count = sum(1 for ip in active_blocked_ips if ip in _TELEMETRY_LEGIT_IPS)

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
    _instance = AdaptSYNShield()

#!/usr/bin/env python3
"""
Custom Mininet Topology for the SDN TCP SYN Flood Defense Benchmark.

Topology layout (OpenFlow 1.0, RemoteController at 127.0.0.1:6633):
    Core switch:
      - s1 (dpid 1) connected to edge switches s2, s3, s4

    Edge switches & hosts:
      - s2 (dpid 2):
          h1  (10.0.0.1/24, 00:00:00:00:00:01) - Victim HTTP server
          h2  (10.0.0.2/24, 00:00:00:00:00:02) - Legitimate user
          h3  (10.0.0.3/24, 00:00:00:00:00:03) - Legitimate user
      - s3 (dpid 3):
          h4  (10.0.0.4/24, 00:00:00:00:00:04) - Legitimate user
          h5  (10.0.0.5/24, 00:00:00:00:00:05) - Legitimate user
          h6  (10.0.0.6/24, 00:00:00:00:00:06) - Legitimate user
      - s4 (dpid 4):
          h7  (10.0.0.7/24, 00:00:00:00:00:07) - Legitimate user
          h8  (10.0.0.8/24, 00:00:00:00:00:08) - Legitimate user
          h9  (10.0.0.9/24, 00:00:00:00:00:09) - Legitimate user
          h10 (10.0.0.10/24, 00:00:00:00:00:0a) - Attacker
          h11 (10.0.0.11/24, 00:00:00:00:00:0b) - Attacker
          h12 (10.0.0.12/24, 00:00:00:00:00:0c) - Attacker

Standalone CLI usage:
    sudo mn --custom ~/sdn_project/topology.py --topo sdnbench \
            --controller=remote,ip=127.0.0.1,port=6633 \
            --switch ovsk,protocols=OpenFlow10
"""

from mininet.cli import CLI
from mininet.log import setLogLevel
from mininet.net import Mininet
from mininet.node import OVSKernelSwitch, RemoteController
from mininet.topo import Topo


CONTROLLER_IP = "127.0.0.1"
CONTROLLER_PORT = 6633


class SDNBenchmarkTopo(Topo):
    """1 core switch (s1) connected to 3 edge switches (s2, s3, s4) and 12 hosts."""

    def build(self):
        # Core switch
        s1 = self.addSwitch("s1", dpid="0000000000000001", protocols="OpenFlow10")

        # Edge switches
        s2 = self.addSwitch("s2", dpid="0000000000000002", protocols="OpenFlow10")
        s3 = self.addSwitch("s3", dpid="0000000000000003", protocols="OpenFlow10")
        s4 = self.addSwitch("s4", dpid="0000000000000004", protocols="OpenFlow10")

        # Core <-> Edge links
        self.addLink(s1, s2)
        self.addLink(s1, s3)
        self.addLink(s1, s4)

        # Helper to add host with deterministic IP and MAC
        def _add_host(idx, switch):
            return self.addHost(
                f"h{idx}",
                ip=f"10.0.0.{idx}/24",
                mac=f"00:00:00:00:00:{idx:02x}",
            ), switch

        host_plan = [
            # s2: victim h1 + legit users h2, h3
            (1, s2), (2, s2), (3, s2),
            # s3: legit users h4, h5, h6
            (4, s3), (5, s3), (6, s3),
            # s4: legit users h7, h8, h9 + attackers h10, h11, h12
            (7, s4), (8, s4), (9, s4),
            (10, s4), (11, s4), (12, s4),
        ]

        for idx, sw in host_plan:
            host, target_sw = _add_host(idx, sw)
            self.addLink(host, target_sw)


topos = {
    "sdnbench": SDNBenchmarkTopo,
}


def build_net(controller_ip=CONTROLLER_IP, controller_port=CONTROLLER_PORT):
    """Instantiate and return a Mininet network with RemoteController and OpenFlow10."""
    topo = SDNBenchmarkTopo()
    controller = RemoteController(
        "c0",
        ip=controller_ip,
        port=controller_port,
    )
    net = Mininet(
        topo=topo,
        controller=controller,
        switch=OVSKernelSwitch,
        autoSetMacs=False,
        autoStaticArp=False,
        waitConnected=False,
    )
    return net


if __name__ == "__main__":
    setLogLevel("info")
    net = build_net()
    try:
        net.start()
        net.waitConnected(timeout=10)
        CLI(net)
    finally:
        net.stop()

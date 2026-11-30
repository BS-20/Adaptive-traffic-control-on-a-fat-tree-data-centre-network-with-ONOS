#!/usr/bin/env python3
"""Counts the hping3 flood that reaches a victim host (TC13). hping3 has no receiver log.

Runs inside the victim's Mininet host:  python3 network/syncount.py <udp|syn> <log> [seconds]
Reads the host's own kernel counters once a second (/proc/net/snmp is per network namespace)
and writes one line per second in the iperf UDP server format, so measure.py reads it like
any other flow. Like iperf, the clock starts when the first flood packet arrives.
  udp: Udp NoPorts, datagrams to a port nobody listens on. The flood port has no listener,
       and the legit iperf flows go to listening ports, so they are not counted.
  syn: Tcp InSegs. The scenario sends no other TCP to the victim.
  spoofsyn: TcpExt IPReversePathFilter. A SYN from a random spoofed source has no route
       back (Mininet hosts only know 10.0.0.0/24), so the kernel's reverse-path filter
       (rp_filter 2, the default) drops it on arrival and counts it there. Legit TCP to
       the same host is not counted, so this works while real TCP clients use the same
       server (ddos with transport tcp). Checked 30 Nov: 1789 of 1930 SYNs counted, the
       rest went out while hping3 was still resolving the victim's MAC.
Rate = packets x bytes on the wire x 8, the unit hping_mbps is set in (106 B UDP, 54 B SYN).
"""
import sys, time

COUNTER = {"udp": ("Udp:", "NoPorts", 106), "syn": ("Tcp:", "InSegs", 54),
           "spoofsyn": ("TcpExt:", "IPReversePathFilter", 54)}


def read(prefix, field):
    with open("/proc/net/netstat" if prefix == "TcpExt:" else "/proc/net/snmp") as f:
        rows = [ln.split() for ln in f if ln.startswith(prefix)]
    return int(rows[1][rows[0].index(field)])


def main():
    mode, log = sys.argv[1], sys.argv[2]
    limit = float(sys.argv[3]) if len(sys.argv) > 3 else 120.0
    prefix, field, wire = COUNTER[mode]
    t_end = time.time() + limit
    with open(log, "w", buffering=1) as out:
        out.write(f"syncount: {mode} flood, counter {prefix} {field}, {wire} B on the wire each\n")
        base = read(prefix, field)
        while read(prefix, field) == base:     # wait for the flood, like an iperf server
            if time.time() > t_end:
                return
            time.sleep(0.05)
        t0, last, i = time.time(), base, 0
        while time.time() < t_end:
            time.sleep(max(0.0, t0 + i + 1 - time.time()))
            now = read(prefix, field)
            n, last = now - last, now
            out.write(f"[  3] {i:4.1f}-{i + 1:4.1f} sec  {n * wire / 1024:.1f} KBytes  "
                      f"{n * wire * 8 / 1e6:.3f} Mbits/sec   0.000 ms    0/{n:6d} (0%)\n")
            i += 1


if __name__ == "__main__":
    main()

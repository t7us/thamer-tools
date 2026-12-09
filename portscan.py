#!/usr/bin/env python3
"""portscan - fast multi-threaded TCP port scanner.

Only scan hosts you own or have permission to test.
Usage: python portscan.py HOST [-p 1-1024 | -p 22,80,443] [-t 0.5] [--json]
"""
import argparse, json, socket
from concurrent.futures import ThreadPoolExecutor

COMMON = {21: "ftp", 22: "ssh", 23: "telnet", 25: "smtp", 53: "dns", 80: "http",
          110: "pop3", 143: "imap", 443: "https", 445: "smb", 3306: "mysql",
          3389: "rdp", 5432: "postgres", 6379: "redis", 8080: "http-alt", 27017: "mongodb"}


def parse_ports(spec):
    ports = set()
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-", 1)
            ports.update(range(int(a), int(b) + 1))
        else:
            ports.add(int(part))
    return sorted(p for p in ports if 0 < p < 65536)


def check(host, port, timeout):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return port
    except OSError:
        return None


def main():
    ap = argparse.ArgumentParser(description="TCP port scanner.")
    ap.add_argument("host")
    ap.add_argument("-p", "--ports", default="1-1024")
    ap.add_argument("-t", "--timeout", type=float, default=0.5)
    ap.add_argument("-w", "--workers", type=int, default=200)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    ip = socket.gethostbyname(a.host)
    ports = parse_ports(a.ports)
    with ThreadPoolExecutor(a.workers) as ex:
        open_ports = [p for p in ex.map(lambda p: check(ip, p, a.timeout), ports) if p]
    res = [{"port": p, "service": COMMON.get(p, "unknown")} for p in open_ports]
    if a.json:
        print(json.dumps({"host": a.host, "ip": ip, "open": res}, indent=2))
    else:
        print(f"Scanning {a.host} ({ip}) - {len(ports)} ports")
        for r in res:
            print(f"  {r['port']:>5}/tcp  open  {r['service']}")
        print(f"{len(res)} open port(s).")


if __name__ == "__main__":
    main()

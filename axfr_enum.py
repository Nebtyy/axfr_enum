#!/usr/bin/env python3
"""
axfr_enum.py
Пример: ./axfr_enum.py -z inlanefreight.htb -s 10.129.156.240

Требует: dig в PATH (обычно присутствует в Kali).
"""
import argparse
import subprocess
import re
import sys
from datetime import datetime
from collections import OrderedDict

# ANSI colors
C = {
    "reset": "\033[0m",
    "bold": "\033[1m",
    "green": "\033[32m",
    "red": "\033[31m",
    "yellow": "\033[33m",
    "cyan": "\033[36m",
    "magenta": "\033[35m",
}

AXFR_RECORD_RE = re.compile(r'^([^\s]+)\.?\s+\d+\s+IN\s+(A|NS|CNAME|TXT|MX|SOA|AAAA|PTR)\b', re.IGNORECASE)
XFR_SIZE_RE = re.compile(r'XFR size:\s*(\d+)\s*records', re.IGNORECASE)
TRANSFER_FAILED_TEXT = 'Transfer failed.'

def run_dig_axfr(target, server, timeout=10):
    cmd = ['dig', 'axfr', target, f'@{server}']
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Timeout after {timeout}s", "stdout": "", "stderr": ""}
    out = proc.stdout.strip()
    err = proc.stderr.strip()
    ok = True
    xfr_size = None
    if TRANSFER_FAILED_TEXT in out or proc.returncode != 0:
        ok = False
    m = XFR_SIZE_RE.search(out)
    if m:
        xfr_size = int(m.group(1))
    return {"ok": ok, "stdout": out, "stderr": err, "xfr_size": xfr_size, "returncode": proc.returncode}

def parse_names_from_axfr_output(axfr_stdout):
    names = []
    for line in axfr_stdout.splitlines():
        line = line.strip()
        m = AXFR_RECORD_RE.match(line)
        if m:
            name = m.group(1)
            # remove trailing dot if any
            if name.endswith('.'):
                name = name[:-1]
            names.append(name)
    # keep order and uniqueness
    uniq = list(OrderedDict.fromkeys(names))
    return uniq

def pretty_heading(text):
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    print(f"{C['bold']}{C['cyan']}== {text} == {now}{C['reset']}")

def print_axfr_result(target, result):
    header = f"AXFR: {target}"
    print(f"\n{C['bold']}{C['magenta']}{header}{C['reset']}")
    if result["ok"] and result.get("xfr_size") is not None:
        print(f"{C['green']}Transfer succeeded: {result['xfr_size']} records.{C['reset']}")
        # print the zone content (but keep it readable)
        print(f"{C['yellow']}-- zone content --{C['reset']}")
        print(result["stdout"])
        print(f"{C['yellow']}-- end zone content --{C['reset']}")
    elif result["ok"] and result.get("xfr_size") is None:
        # sometimes dig returns zone content but no XFR size line
        print(f"{C['green']}Transfer may have succeeded (no XFR size found).{C['reset']}")
        print(result["stdout"][:2000] or "(no stdout)")
    else:
        # failed
        print(f"{C['red']}Transfer failed or error.{C['reset']}")
        if result["stdout"]:
            # dig prints a friendly "Transfer failed." in stdout
            print(result["stdout"].splitlines()[:20])
        if result["stderr"]:
            print(f"{C['red']}dig stderr:{C['reset']} {result['stderr']}")

def main():
    parser = argparse.ArgumentParser(description="Enumerate AXFR on zone and try AXFR for each subdomain found.")
    parser.add_argument('-z', '--zone', required=True, help='Zone name (e.g. inlanefreight.htb)')
    parser.add_argument('-s', '--server', required=True, help='DNS server IP (e.g. 10.129.156.240)')
    parser.add_argument('-t', '--timeout', type=int, default=10, help='dig timeout seconds for each AXFR (default 10)')
    parser.add_argument('--no-sub', action='store_true', help='Do not enumerate subdomain AXFRs, only run zone AXFR')
    args = parser.parse_args()

    pretty_heading(f"Zone AXFR: {args.zone} @ {args.server}")
    zone_result = run_dig_axfr(args.zone, args.server, timeout=args.timeout)
    print_axfr_result(args.zone, zone_result)

    if args.no_sub:
        return

    if not zone_result["ok"]:
        print(f"{C['yellow']}Zone AXFR failed — still attempting to parse any names from output if present.{C['reset']}")

    # parse names (may be empty)
    names = parse_names_from_axfr_output(zone_result["stdout"])
    # remove the zone apex (we already tried it) and common root placeholders
    filtered = [n for n in names if n and n.lower() != args.zone.lower() and n.lower() != f"@".lower()]

    if not filtered:
        print(f"{C['yellow']}No subdomain names found in zone AXFR output to try individually.{C['reset']}")
        return

    print(f"\n{C['bold']}{C['cyan']}Found {len(filtered)} unique names to try AXFR individually:{C['reset']}")
    for n in filtered:
        print(f" - {n}")
    # iterate
    for n in filtered:
        pretty_heading(f"Trying AXFR for {n}")
        res = run_dig_axfr(n, args.server, timeout=args.timeout)
        print_axfr_result(n, res)

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\nInterrupted by user", file=sys.stderr)
        sys.exit(1)

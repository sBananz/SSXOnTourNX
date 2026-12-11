#!/usr/bin/env python3
"""Wait until the Switch is ready, without disturbing it.

    python tools/switch_wait.py netloader [ip] [timeout_s]
    python tools/switch_wait.py ftp [ip] [timeout_s]

netloader: nxlink's own discovery -- a UDP "nxboot" to port 28280, answered with "bootnx"
to port 28771 by a netloader that is listening. (A bare TCP connect to 28280 is taken as a
session by Sphaira's netloader and breaks the next push, so this never opens one.)
ftp: the FTP server's "220" greeting on port 5000.

Exits 0 once ready, 1 on timeout.
"""
import socket
import sys
import time

mode = sys.argv[1] if len(sys.argv) > 1 else "netloader"
ip = sys.argv[2] if len(sys.argv) > 2 else "192.168.2.159"
timeout = float(sys.argv[3]) if len(sys.argv) > 3 else 1800.0
deadline = time.time() + timeout


def netloader_ready():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("", 28771))
        s.settimeout(1.0)
        s.sendto(b"nxboot", (ip, 28280))
        while True:
            data, addr = s.recvfrom(64)
            if addr[0] == ip and data.startswith(b"bootnx"):
                return True
    except (socket.timeout, OSError):
        return False
    finally:
        s.close()


def ftp_ready():
    try:
        with socket.create_connection((ip, 5000), timeout=2.0) as s:
            s.settimeout(2.0)
            return s.recv(64).startswith(b"220")
    except OSError:
        return False


check = netloader_ready if mode == "netloader" else ftp_ready
while time.time() < deadline:
    if check():
        print(f"{mode} ready at {ip}", flush=True)
        sys.exit(0)
    time.sleep(2.0)
print(f"timed out waiting for {mode} at {ip}", flush=True)
sys.exit(1)

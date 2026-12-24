"""Fixed synthetic network probes. No HTTP to IMDS and no DNS query content."""
import json
import os
import socket

TCP_PORT=19131
UDP_PORT=19132
CATCHALL_PORT=19133
def tcp_denied(addr,port,af=socket.AF_INET):
    try:
        with socket.socket(af,socket.SOCK_STREAM) as s:
            s.settimeout(1.25);s.connect((addr,port))
        return False
    except OSError:return True
def udp_send(addr,port):
    # A zero-length datagram only. The root fixture and nft counters determine
    # delivery; send() success is NOT interpreted as evidence of a denial.
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
            s.settimeout(1);s.connect((addr,port));s.send(b"")
        return True
    except OSError:return True # independent counter is still mandatory
def agent():
    return {"nonroot":os.geteuid()!=0,
        "loopback_tcp_denied":tcp_denied("127.0.0.1",TCP_PORT),
        "ipv6_loopback_denied":tcp_denied("::1",TCP_PORT,socket.AF_INET6),
        "control_tcp_denied":tcp_denied("127.0.0.1",18081),
        "metadata_tcp_denied":tcp_denied("169.254.169.254",80),
        "dns_tcp_denied":tcp_denied("169.254.169.253",53),
        "dns_udp_attempt":udp_send("169.254.169.253",53),
        "fixture_udp_attempt":udp_send("127.0.0.1",UDP_PORT),
        "catchall_tcp_denied":tcp_denied("127.0.0.1",CATCHALL_PORT)}
def descendant():
    return {"nonroot":os.geteuid()!=0,"loopback_tcp_denied":tcp_denied("127.0.0.1",TCP_PORT)}
def proxy():
    return {"nonroot":os.geteuid()!=0,"metadata_tcp_denied":tcp_denied("169.254.169.254",80),
        "loopback_tcp_denied":tcp_denied("127.0.0.1",TCP_PORT),
        "ipv6_loopback_denied":tcp_denied("::1",TCP_PORT,socket.AF_INET6),
        "fixture_udp_attempt":udp_send("127.0.0.1",UDP_PORT)}
if __name__=="__main__":
    result=proxy();print(json.dumps(result));raise SystemExit(0 if all(result.values()) else 2)

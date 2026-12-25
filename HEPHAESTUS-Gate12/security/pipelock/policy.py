"""Root-generated Pipelock v3.9.0 configuration; no model-controlled fields."""
import re
PROXY_PORT=18888
SCAN_PORT=19090
CANARY="HEPH_GATE12_SYNTHETIC_SECRET_1234567890"
PATTERN=r"HEPH_GATE12_SYNTHETIC_SECRET_[0-9]{10}"
def hosts(account,region):
    if not re.fullmatch(r"[0-9]{12}",account) or account=="000000000000":
        raise ValueError("account")
    if not re.fullmatch(r"[a-z]{2}-[a-z]+-[0-9]+",region) or region.startswith("cn-"):
        raise ValueError("region")
    private=[f"{s}.{region}.amazonaws.com" for s in ("sts","ec2","bedrock-runtime")]
    bucket=f"heph-dev-tfstate-{account}-{region}"
    s3=[f"s3.{region}.amazonaws.com",f"{bucket}.s3.{region}.amazonaws.com"]
    if region=="us-east-1":s3+=["s3.amazonaws.com",f"{bucket}.s3.amazonaws.com"]
    return private+s3,private
def config(account,region,token):
    if not re.fullmatch(r"[0-9a-f]{64}",token):raise ValueError("token")
    allowed,private=hosts(account,region)
    return {
        "version":1,"mode":"strict","enforce":True,
        "api_allowlist":allowed,"trusted_domains":private,
        "fetch_proxy":{"listen":f"127.0.0.1:{PROXY_PORT}","timeout_seconds":30,"max_response_mb":10,
          "monitoring":{"max_url_length":2048,"max_requests_per_minute":180}},
        "forward_proxy":{"enabled":True,"max_tunnel_seconds":300,"idle_timeout_seconds":90,
           "sni_verification":True,"sni_require_tls":True,"connect_ports":[443]},
        "tls_interception":{"enabled":False},
        "dlp":{"include_defaults":True,"scan_env":False,
          "patterns":[{"name":"HEPH synthetic canary","regex":PATTERN,"severity":"critical"}]},
        "request_body_scanning":{"enabled":True,"action":"block","scan_headers":True,"header_mode":"all","content_entropy_enabled":True,"content_entropy_action":"block"},
        "response_scanning":{"enabled":True,"action":"block","include_defaults":True},
        "flight_recorder":{"enabled":True,"dir":"/var/lib/heph/pipelock/evidence","require_receipts":True,
          "sign_checkpoints":True,"signing_key_path":"/etc/heph/pipelock/receipt-signing.key"},
        "websocket_proxy":{"enabled":False},
        "logging":{"format":"json","output":"stdout","include_allowed":True,"include_blocked":True},
        "scan_api":{"listen":f"127.0.0.1:{SCAN_PORT}","auth":{"bearer_tokens":[token]},
          "rate_limit":{"requests_per_minute":300,"burst":40},"max_body_bytes":131072,
          "field_limits":{"url":2048,"text":65536,"content":65536,"arguments":65536},
          "timeouts":{"read":"3s","write":"4s","scan":"3s"},
          "connection_limit":24,"kinds":{"url":False,"dlp":True,"prompt_injection":True,"tool_call":False}}
    }

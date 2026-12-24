"""Selected upstream artifact, no network access at runtime."""
from pathlib import Path
import hashlib
import tarfile
from core.planner_toolchain import file_sha
NAME="pipelock_3.9.0_linux_amd64.tar.gz"
VERSION="v3.9.0"
URL=f"https://github.com/pipelab-org/pipelock/releases/download/{VERSION}/{NAME}"
SHA="44b9651a8a26f3b1a488959d9168644cdc0b0d18b5efd509e4db4f6ca983b31c"
BINARY_SHA="0bb5fdc67f6aca37504dda50bb522c408e816ce39fa1f72337fecc8ddc40fa44"
MAX=80*1024*1024
def unpack(path):
    if file_sha(Path(path),MAX)!=SHA:raise ValueError("Pipelock archive pin mismatch")
    expected={"pipelock","LICENSE"};data={}
    with tarfile.open(path,"r:gz") as tar:
        for m in tar:
            if m.name not in expected:continue
            if m.name in data or not m.isfile() or not 0<m.size<=MAX:raise ValueError("Unsafe Pipelock member")
            with tar.extractfile(m) as f:raw=f.read(MAX+1)
            if len(raw)!=m.size:raise ValueError("Pipelock size mismatch")
            if m.name=="pipelock" and hashlib.sha256(raw).hexdigest()!=BINARY_SHA:raise ValueError("Pipelock binary pin mismatch")
            data[m.name]=raw
    if data.keys()!=expected:raise ValueError("Pipelock archive incomplete")
    return {"bin/pipelock":data["pipelock"],"security/pipelock/THIRD_PARTY_LICENSE":data["LICENSE"]}

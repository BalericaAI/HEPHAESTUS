"""Pin the release archive and exact selected binaries. Operator-side only."""
from pathlib import Path
import hashlib
import tarfile
from core.planner_toolchain import file_sha
NAME="agentsh_0.20.6_linux_amd64.tar.gz"
VERSION="v0.20.6"
URL=f"https://github.com/canyonroad/agentsh/releases/download/{VERSION}/{NAME}"
SHA="e46cb47fe51a6a4fd24f5610730ef8776a1420b931f2a4b9aa106704caeba29e"
MAX=80*1024*1024
BINARIES={"agentsh":"5a0670659c0ce2c73efcc5727e92c1961b21306f97603e880a949820aeec3db8",
          "agentsh-unixwrap":"2bf6422ea11a73abb67ac9144fb0aadc6d6b71990e82b4bf4475e6d1b4fe003f"}

def unpack(path):
    path=Path(path)
    if file_sha(path,MAX)!=SHA:raise ValueError("AgentSH archive pin mismatch")
    expected=set(BINARIES)|{"LICENSE"}
    data={}
    with tarfile.open(path,"r:gz") as tar:
        for member in tar:
            if member.name not in expected:continue
            if member.name in data or not member.isfile() or not 0<member.size<=MAX:
                raise ValueError("Unexpected AgentSH archive member")
            with tar.extractfile(member) as f:raw=f.read(MAX+1)
            if len(raw)!=member.size:raise ValueError("AgentSH size mismatch")
            if member.name in BINARIES and hashlib.sha256(raw).hexdigest()!=BINARIES[member.name]:
                raise ValueError("AgentSH binary digest mismatch")
            data[member.name]=raw
    if data.keys()!=expected:raise ValueError("AgentSH archive incomplete")
    return {"bin/"+k:v for k,v in data.items() if k in BINARIES}|{"security/agentsh/THIRD_PARTY_LICENSE":data["LICENSE"]}

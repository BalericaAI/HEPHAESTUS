#!/usr/bin/env python3
"""Root-only OFF-HOST install of exact reviewed release to dedicated executor."""
import argparse,hashlib,os,stat,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from infra.terraform.modules.runtime.bootstrap import extract
DEST=Path("/opt/heph-executor/toolchain")
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--release",type=Path,required=True);p.add_argument("--expected-sha256",required=True)
    a=p.parse_args()
    try:
        if os.geteuid()!=0 or Path("/etc/heph/settings.json").exists() or len(a.expected_sha256)!=64:raise ValueError()
        if DEST.exists() or DEST.is_symlink():raise ValueError()
        DEST.parent.mkdir(mode=0o755,exist_ok=True)
        for name in (DEST.parent,*DEST.parent.parents):
            st=name.lstat()
            if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022:raise ValueError()
        # Copy and hash in a private root directory before parsing/extracting.
        with tempfile.TemporaryDirectory(dir=DEST.parent,prefix=".install-") as tmp:
            d=Path(tmp);archive=d/"release.tar.gz";h=hashlib.sha256();n=0
            with a.release.open("rb") as src,archive.open("xb") as out:
                while chunk:=src.read(1024*1024):
                    n+=len(chunk)
                    if n>400*1024*1024:raise ValueError()
                    h.update(chunk);out.write(chunk)
            if h.hexdigest()!=a.expected_sha256:raise ValueError()
            stage=d/"toolchain";stage.mkdir(mode=0o755);extract(archive,stage)
            with (stage/"release.sha256").open("x") as f:f.write(a.expected_sha256+"\n")
            (stage/"release.sha256").chmod(0o644)
            stage.rename(DEST)
        print("GATE17_TOOLCHAIN_INSTALLED")
        return 0
    except Exception:
        print("GATE17_TOOLCHAIN_INSTALL_BLOCKED",file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())

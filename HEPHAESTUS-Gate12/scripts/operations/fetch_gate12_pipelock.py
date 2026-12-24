#!/usr/bin/env python3
import pathlib
import sys
import urllib.request
import tempfile
import os
ROOT=pathlib.Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from scripts.operations.pipelock_release import URL,NAME,MAX,unpack
def main():
    d=ROOT/".heph/gate12/download";d.mkdir(parents=True,exist_ok=True)
    dest=d/NAME
    if dest.exists():
        unpack(dest);print(dest);return
    with tempfile.NamedTemporaryFile(dir=d,delete=False) as f:
        p=pathlib.Path(f.name)
        try:
            with urllib.request.urlopen(URL,timeout=90) as r:
                n=0
                while b:=r.read(1024*1024):
                    n+=len(b)
                    if n>MAX:raise ValueError("Archive too large")
                    f.write(b)
            f.flush();unpack(p)
            os.link(p,dest);print(dest)
        finally:p.unlink()
if __name__=="__main__":main()

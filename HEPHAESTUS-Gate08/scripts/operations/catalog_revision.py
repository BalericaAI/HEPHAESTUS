"""Human build-time verification of the explicit reviewed Git commit."""
from pathlib import Path
import re
import subprocess
from core.catalog import scan,verify_files,PATHS,MANIFEST,sha
from core.contract_io import parse_contract,ContractRejected
from core.request_boundary import CatalogPin
from schemas.catalog import CatalogManifest

PREFIX="infra/terraform/catalog/"

def git(root,*args):
    cp=subprocess.run(["git","-C",str(root),*args],check=True,stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,timeout=30)
    return cp.stdout

def reviewed_catalog(root,revision):
    root=Path(root).resolve()
    if not re.fullmatch("[0-9a-f]{40}",revision):
        raise ContractRejected("CATALOG_REVISION_REQUIRED")
    if git(root,"rev-parse","--show-toplevel").decode().strip()!=str(root):
        raise ContractRejected("CATALOG_REPO_ROOT")
    if git(root,"cat-file","-t",revision)!=b"commit\n":
        raise ContractRejected("CATALOG_REVISION_NOT_COMMIT")
    found=scan(root/PREFIX,require_root=False)
    paths=[]
    for rec in git(root,"ls-tree","-r","-z",revision,"--",PREFIX).split(b"\0"):
        if not rec:continue
        desc,path=rec.split(b"\t",1)
        mode,kind,obj=desc.decode("ascii").split()
        p=path.decode("ascii")
        if not p.startswith(PREFIX) or mode!="100644" or kind!="blob":
            raise ContractRejected("CATALOG_GIT_MODE")
        name=p[len(PREFIX):]
        if name not in PATHS or git(root,"cat-file","blob",obj)!=found[name]:
            raise ContractRejected("CATALOG_GIT_CONTENT")
        paths.append(name)
    if tuple(sorted(paths))!=PATHS:raise ContractRejected("CATALOG_GIT_FILE_SET")
    m=parse_contract(CatalogManifest,found[MANIFEST])
    return verify_files(found,CatalogPin(revision=revision,
        catalog_sha256=sha(found[MANIFEST]),module_sha256=m.module_sha256))

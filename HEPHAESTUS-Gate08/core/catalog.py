"""Verify an exact reviewed local catalog; never fetch modules or execute Terraform."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import stat
from core.contract_io import canonical_bytes, parse_contract, ContractRejected
from core.request_boundary import CatalogPin
from schemas.catalog import CatalogManifest, FileDigest, ModuleMetadata, ModuleConstraints

MODULE = "ec2/0.1.0/"
TF_FILES = ("main.tf", "outputs.tf", "variables.tf", "versions.tf")
LOCK = ".terraform.lock.hcl"
MANIFEST = "manifest.json"
FILES = tuple(sorted((LOCK, *(MODULE+x for x in TF_FILES),
                       MODULE+"metadata.json",MODULE+"constraints.json",
                       MODULE+"tests/reference.tftest.hcl")))
PATHS = tuple(sorted((MANIFEST,*FILES)))
CATALOG_ROOT = Path("/opt/heph/runtime/infra/terraform/catalog")
PIN_PATH = Path("/opt/heph/runtime/config/gate08.catalog-pin.json")

def sha(data):
    return hashlib.sha256(data).hexdigest()

def descriptor(path,data):
    return FileDigest(path=path,sha256=sha(data),size=len(data))

def module_digest(entries):
    # Domain-separated canonical sequence; paths, exact byte counts and byte hashes.
    import json
    payload=[x.model_dump(mode="json") for x in entries if x.path.startswith(MODULE)]
    return sha(b"HEPH-MODULE-v1\0"+json.dumps(payload,sort_keys=True,separators=(",",":")).encode("ascii"))

def protected(path, *, directory, require_root):
    st=path.lstat()
    if not (stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)):
        raise ContractRejected("CATALOG_UNSAFE_PATH")
    if require_root and (st.st_uid!=0 or st.st_mode & 0o022):
        raise ContractRejected("CATALOG_UNPROTECTED")
    return st

def read_file(path, *, require_root):
    st=protected(path,directory=False,require_root=require_root)
    if not 1<=st.st_size<=65536:raise ContractRejected("CATALOG_FILE_SIZE")
    with path.open("rb") as f:raw=f.read(65537)
    if len(raw)!=st.st_size:raise ContractRejected("CATALOG_FILE_SIZE")
    return raw

def scan(root, *, require_root):
    # Exact files and directories, with bounded traversal and no symlink following.
    expected_dirs={Path(p).parent.as_posix() for p in PATHS}
    expected_dirs|={a.as_posix() for p in PATHS for a in Path(p).parents}
    if require_root:
        for a in root.parents:protected(a,directory=True,require_root=True)
    found={}
    def walk(d,rel):
        protected(d,directory=True,require_root=require_root)
        with __import__("os").scandir(d) as listing:
            for e in listing:
                name=(Path(rel)/e.name).as_posix()
                p=Path(e.path)
                if name in PATHS:
                    found[name]=read_file(p,require_root=require_root)
                elif name in expected_dirs and name!=".":
                    walk(p,name)
                else:raise ContractRejected("CATALOG_UNEXPECTED_FILE")
    walk(root,".")
    if tuple(sorted(found))!=PATHS:raise ContractRejected("CATALOG_MISSING_FILE")
    return found

@dataclass(frozen=True)
class VerifiedCatalog:
    pin: CatalogPin
    files: tuple[tuple[str,bytes],...]

    def bytes_for(self,path):
        for k,v in self.files:
            if k==path:return v
        raise ContractRejected("CATALOG_MISSING_FILE")

def verify_files(found,pin):
    pin=CatalogPin.model_validate(pin,strict=True)
    if tuple(sorted(found))!=PATHS:raise ContractRejected("CATALOG_FILE_SET")
    if sha(found[MANIFEST])!=pin.catalog_sha256:
        raise ContractRejected("CATALOG_MANIFEST_MISMATCH")
    manifest=parse_contract(CatalogManifest,found[MANIFEST])
    entries=tuple(descriptor(k,found[k]) for k in FILES)
    if manifest.files!=entries or manifest.module_sha256!=module_digest(entries) or manifest.module_sha256!=pin.module_sha256:
        raise ContractRejected("CATALOG_CONTENT_MISMATCH")
    parse_contract(ModuleMetadata,found[MODULE+"metadata.json"])
    # Pydantic Literal uses Python equality for bool/int; enforce exactly typed
    # representation by comparing the canonical JSON bytes after parsing.
    import json
    constraints=parse_contract(ModuleConstraints,found[MODULE+"constraints.json"])
    if json.dumps(json.loads(found[MODULE+"constraints.json"]),sort_keys=True,separators=(",",":"))!=canonical_bytes(constraints).decode("ascii"):
        raise ContractRejected("CATALOG_CONSTRAINT_MISMATCH")
    return VerifiedCatalog(pin,tuple((k,found[k]) for k in PATHS))

def load_verified(root=CATALOG_ROOT,pin_path=PIN_PATH,*,require_root=True):
    root,pin_path=Path(root),Path(pin_path)
    if require_root:
        for a in pin_path.parents:protected(a,directory=True,require_root=True)
    pin=parse_contract(CatalogPin,read_file(pin_path,require_root=require_root))
    return verify_files(scan(root,require_root=require_root),pin)

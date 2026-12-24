"""Private, single-host checkpoint and attempt journal. Not an evidence authority."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import sqlite3
import stat
from core.contract_io import ContractRejected
from agents.validation_agent import private_dir
from langgraph.checkpoint.sqlite import SqliteSaver

STORE=Path("/var/lib/heph/gate10")
class RecoveryRequired(RuntimeError):
    """A node may have executed but its successful outcome was not checkpointed."""

def private_file(path):
    try:fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    except OSError:raise ContractRejected("UNSAFE_WORKFLOW_FILE") from None
    s=os.fstat(fd)
    if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.geteuid() or s.st_mode & 0o077 or s.st_nlink!=1:
        os.close(fd)
        raise ContractRejected("UNSAFE_WORKFLOW_FILE")
    return fd

class Journal:
    def __init__(self,conn):
        self.conn=conn
        self.conn.execute("CREATE TABLE IF NOT EXISTS attempts (thread TEXT NOT NULL, node TEXT NOT NULL, PRIMARY KEY(thread,node))")
        self.conn.commit()
    def reserve(self,thread,node):
        try:
            with self.conn:
                self.conn.execute("INSERT INTO attempts(thread,node) VALUES (?,?)",(thread,node))
        except sqlite3.IntegrityError:raise RecoveryRequired("UNCERTAIN_NODE_ATTEMPT") from None
    def attempts(self,thread):
        return {row[0] for row in self.conn.execute("SELECT node FROM attempts WHERE thread=?",(thread,))}

@contextmanager
def open_store(root=STORE):
    root=Path(root)
    private_dir(root)
    old=os.umask(0o077)
    lock=None
    dbs=[]
    try:
        lock=private_file(root/".workflow.lock")
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise ContractRejected("WORKFLOW_BUSY") from None
        for name in ("checkpoints.sqlite","attempts.sqlite"):
            path=root/name
            os.close(private_file(path))
            for suffix in ("-wal","-shm","-journal"):
                side=Path(str(path)+suffix)
                if side.exists() or side.is_symlink():os.close(private_file(side))
            db=sqlite3.connect(path,check_same_thread=False,timeout=5)
            dbs.append(db)
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
        # Only primitive JSON-string graph values; no pickle fallback.
        from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
        # Reject all dynamic msgpack extension reconstruction. The graph uses only
        # plain strings, maps, lists and scalars; no arbitrary Python objects.
        def reject_extension(code,data):
            raise ContractRejected("UNSUPPORTED_CHECKPOINT_EXTENSION")
        saver=SqliteSaver(dbs[0],serde=JsonPlusSerializer(pickle_fallback=False,
                            __unpack_ext_hook__=reject_extension))
        yield saver,Journal(dbs[1])
    finally:
        for db in reversed(dbs):db.close()
        if lock is not None:os.close(lock)
        os.umask(old)

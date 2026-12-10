"""Reproducible, fixed-module stdlib zipapp builder; no install or sudo."""
import argparse
import hashlib
import io
import os
from pathlib import Path
import zipfile

MODULES=("__init__.py","apt_target.py","apt_cleanup.py","scratch_cleanup.py","scratch_target.py")
SHEBANG=b"#!/usr/bin/python3 -IS\n"
ENTRY=b"from sasd_admin.scratch_target import main\nraise SystemExit(main())\n"

def build():
    """Bytes from installed source, no arbitrary modules or path input."""
    folder=Path(__file__).parent
    output=io.BytesIO()
    output.write(SHEBANG)
    entries={"__main__.py":ENTRY}
    for name in MODULES:
        # Keep the already released helper package identity stable across
        # controller-only version bumps; identical bytes to 0.32.1.
        raw=(b'"""Shared SASD administration toolbox."""\n__version__ = "0.32.1"\n'
             if name=="__init__.py" else (folder/name).read_bytes())
        if len(raw)>128*1024:
            raise ValueError("Bundle source oversized")
        entries["sasd_admin/"+name]=raw
    with zipfile.ZipFile(output,"w",compression=zipfile.ZIP_STORED) as archive:
        for name,raw in sorted(entries.items()):
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0))
            info.create_system=3
            info.external_attr=0o100644<<16
            archive.writestr(info,raw)
    data=output.getvalue()
    if len(data)>512*1024:
        raise ValueError("Bundle oversized")
    return data

def main(argv=None):
    parser=argparse.ArgumentParser(description="Build local check-only scratch helper; never installs it.")
    parser.add_argument("output",type=Path)
    args=parser.parse_args(argv)
    if os.getuid()==0 or os.geteuid()==0:
        parser.error("Build as an unprivileged user, not root.")
    raw=build()
    fd=os.open(args.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    print(hashlib.sha256(raw).hexdigest())
    return 0

if __name__=="__main__":
    raise SystemExit(main())

"""Private W2.4.1 test volume. Only ever bind HTTPS to IPv4 loopback."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import ssl
import subprocess
import sys
from urllib.parse import urlsplit


def origin_host(origin):
    from kk.accounts import validate_public_origin
    url = urlsplit(validate_public_origin(origin))
    if (url.hostname.rstrip(".") in ("kk.michaelswarm.site", "review.invalid")
            or url.port is None or url.port < 1024):
        raise SystemExit("Use a dedicated HTTPS test name and explicit unprivileged port")
    return url.hostname, url.port


def initialize(root, args):
    from kk.account_stats import AccountStats
    from kk.rights import key_batch

    host, _ = origin_host(args.origin)
    build = args.client.resolve(strict=True) / "KartaUI/account/build.py"
    if not build.is_file():
        raise SystemExit("Missing client checkout")
    if any((folder / ".git/HEAD").is_file() or (folder / ".git").is_file() for folder in root.parents):
        raise SystemExit("Keep test volume outside Git")
    root.mkdir(mode=0o700, exist_ok=False)
    subprocess.run([sys.executable, build, root/"test-release.luau",
                    "--origin", args.origin, "--lab"], check=True)
    san = "IP:127.0.0.1" if host=="127.0.0.1" else "DNS:"+host
    subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes",
                    "-subj","/CN="+host,"-addext","subjectAltName="+san,
                    "-addext","basicConstraints=critical,CA:FALSE",
                    "-days","7","-keyout",root/"key.pem","-out",root/"cert.pem"],
                   stderr=subprocess.DEVNULL,check=True)
    db=AccountStats(root/"lab.sqlite")
    with db.tx() as c:
        grants=key_batch(c,dict(days=7,valid=7,slots=3,features=["stats","dashboard"]),db.now())
    (root/"activation.txt").write_text(grants["keys"][0],encoding="ascii")
    (root/"w241.json").write_text(json.dumps({"origin":args.origin}),encoding="ascii")


def status(root):
    with sqlite3.connect((root/"lab.sqlite").as_uri()+"?mode=ro",uri=True) as db:
        for table in ("profiles","devices","w_consent","w_session","w_batch","w_point","w_latest"):
            print(table,db.execute("SELECT COUNT(*) FROM "+table).fetchone()[0])
        for kind,n,at in db.execute("SELECT kind,COUNT(*),MAX(at) FROM w_snapshot GROUP BY kind"):
            if kind in {"stock","overview","gear"}:
                print(kind,n,at)


def serve(root, origin):
    from aiohttp import web
    from kk.account_stats import AccountStats
    from kk.accounts import Accounts
    from kk.api import application
    from kk.cabinet import install
    from kk.pipeline import Local
    from kk.runtime_lock import acquire_lock

    _,port=origin_host(origin)
    tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(root/"cert.pem",root/"key.pem")

    def mailbox(address, url):
        if address.endswith("@example.invalid"):
            temp=root/"mail.tmp"
            temp.write_text(url,encoding="ascii")
            temp.replace(root/"mail.txt")

    with acquire_lock(root/"runtime.lock"):
        db=AccountStats(root/"lab.sqlite")
        app=application(db,Local(),False)
        install(app,Accounts(db,mailbox,origin=origin,bot_username="KK_review_bot"))
        print(origin+"/register",flush=True)
        web.run_app(app,host="127.0.0.1",port=port,ssl_context=tls,access_log=None,print=None)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--volume",type=Path,default=Path.home()/".karta-w241")
    commands=parser.add_subparsers(dest="action",required=True)
    init=commands.add_parser("init")
    init.add_argument("--origin",default="https://127.0.0.1:8443")
    init.add_argument("--client",type=Path,required=True)
    commands.add_parser("serve")
    commands.add_parser("status")
    args=parser.parse_args()
    if os.name!="posix":
        parser.error("Use an isolated Linux environment with POSIX file permissions")
    os.umask(0o077)
    for name in list(os.environ):
        if name.startswith("KK_"):
            del os.environ[name]
    os.environ.update(KK_MODE="local",KK_W2_LAB="1",KK_WEBSITE_W1="1")
    if args.volume.is_symlink():
        parser.error("Refusing linked volume")
    root=args.volume.resolve()
    if args.action=="init":
        initialize(root,args)
        return
    if root.stat().st_uid!=os.getuid() or root.stat().st_mode & 0o077:
        parser.error("Use a private, owner-only test volume")
    if any(p.is_symlink() for p in root.iterdir()) or not (root/"lab.sqlite").is_file():
        parser.error("Unexpected volume layout")
    origin=json.loads((root/"w241.json").read_text())["origin"]
    if args.action=="status":
        status(root)
    else:
        serve(root,origin)


if __name__=="__main__":
    main()

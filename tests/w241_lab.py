"""One disposable volume, real registration and pairing. python -m tests.w241_lab CLIENT"""
import asyncio
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
from pathlib import Path
from aiohttp import ClientSession, CookieJar, TCPConnector
from tests.test_overview import full
from tests.test_telemetry import opening, batch


async def smoke(root,client):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        url=f"https://127.0.0.1:{sock.getsockname()[1]}"
    command=[sys.executable,"-m","ops.native_lab","--volume",root]
    subprocess.run(command+["init","--client",client,"--origin",url],check=True)
    tls=ssl.create_default_context(cafile=root/"cert.pem")
    proc=subprocess.Popen(command+["serve"],stdout=subprocess.DEVNULL)
    try:
        async with ClientSession(cookie_jar=CookieJar(unsafe=True),connector=TCPConnector(ssl=tls)) as http:
            for _ in range(100):
                try:
                    async with http.get(url+"/register") as r:
                        assert r.status==200
                        break
                except ConnectionRefusedError:
                    await asyncio.sleep(.1)
                except OSError as exc:
                    if getattr(exc,"errno",None)!=111:
                        raise
                    await asyncio.sleep(.1)
            async with http.get(url+"/kk/v1/csrf") as r:
                csrf=(await r.json())["csrf"]
            async def post(path,data,token=None):
                nonlocal csrf
                headers={"Origin":url,"X-CSRF":csrf} if not token else {"Authorization":"Bearer "+token}
                async with http.post(url+"/kk/"+path,json=data,headers=headers) as r:
                    result=await r.json()
                    assert r.status in (200,202),(path,r.status,result.get("error"))
                    csrf=result.get("csrf",csrf)
                    return result

            secret=secrets.token_urlsafe(24)
            await post("v1/register/start",dict(username="LabOwner",email="lab@example.invalid",consent=True))
            link=(root/"mail.txt").read_text()
            assert link.startswith(url+"/verify#")
            await post("v1/register/finish",dict(avatar="bee3d:Baby Bee", token=link.split("#")[1],password=secret))
            await post("v1/activate",dict(key=(root/"activation.txt").read_text()))
            pid=(await post("v1/profiles",dict(name="LabBee")))["pid"]
            await post("v2/consent",dict(pid=pid,rev=0,stats=True,history=True,inventory=True,bag=True,diagnostics=False))
            pair=await post("v1/pair",dict(name="Lab"))
            await post("v1/pair/decision",dict(user_code=pair["user_code"],approve=True,pid=pid,password=secret))
            tok=(await post("v1/pair/poll",dict(device_code=pair["device_code"])))["token"]
            assert (await post("v2/permissions",dict(schema=1),tok))["inventory"]
            sid=(await post("v2/sessions",opening(),tok))["sid"]
            await post("v2/batches",dict(batch(sid,1,(0,"0"),(1,"9"*30)),native=full()),tok)
            d=dict(pid=pid,view="overview")
            row=(await post("v2/latest",d))["rows"][0]
            assert row["session"]["honey_hour"]==str(int("9"*30)*3600)
            previous=dict(row["stock"],rev=1,sid=sid,pid=pid)
            await post("v2/batches",dict(batch(sid,2,(2,"0")),native=dict(stock={"0"*48:"0"})),tok)
            assert (await post("v2/latest",dict(d,previous=previous)))["rows"][0]["changes"]["0"*48]=="-"+"9"*30
            await post("v2/erase",dict(pid=pid,rev=1,password=secret))
            print("Isolated TLS registration, key, profile, consent, pair, max snapshot, rate, diff, erase OK")
    finally:
        proc.terminate()
        proc.wait(timeout=10)


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(smoke(Path(tmp)/"volume",sys.argv[1]))

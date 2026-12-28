"""Check the two TLS listeners without relying on browser trust settings."""
import json
import os
import ssl
import subprocess
import sys
import tempfile
from http.client import HTTPSConnection, HTTPException
from pathlib import Path
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.serialization.pkcs12 import load_key_and_certificates
from saddle.store import home


def check(folder):
    ctx = ssl.create_default_context(cadata=(folder/"ca.cer").read_bytes())
    key, cert, _ = load_key_and_certificates((folder/"client.p12").read_bytes(),
                                             (folder/"password.txt").read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        pem = Path(tmp)/"client.pem"
        password = os.urandom(20).hex().encode()
        pem.write_bytes(key.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.PKCS8,
                         ser.BestAvailableEncryption(password))+cert.public_bytes(ser.Encoding.PEM))
        ctx.load_cert_chain(pem,password=password)
    for host in json.loads((folder/"hosts.json").read_text()):
        url = "https://"+("["+host+"]" if ":" in host else host)+":18443"
        def request(context,origin=None,action="overview"):
            conn = HTTPSConnection(host,18443,context=context,timeout=6)
            try:
                if origin:
                    conn.request("POST","/api",json.dumps(dict(action=action)),{"Origin":origin,"Content-Type":"application/json"})
                else:
                    conn.request("GET","/")
                r=conn.getresponse()
                return r.status,r.read()
            finally:
                conn.close()
        assert request(ctx)[0]==200
        status,body=request(ctx,url)
        assert status==200 and "projects" in json.loads(body)
        for action in ("integration-preview","integration-install","integration-undo"):
            status,body=request(ctx,url,action)
            assert status==200 and "仅在本机" in json.loads(body)["error"]
        assert request(ctx,"https://other.invalid")[0]==403
        try:
            request(ssl.create_default_context(cadata=(folder/"ca.cer").read_bytes()))
        except (OSError,HTTPException):
            pass
        else:
            raise AssertionError("Connection without certificate accepted")
        print(url,"verified")


if __name__=="__main__":
    if "--deployed" in sys.argv:
        check(home()/"remote")
    else:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["SADDLE_HOME"]=tmp
            cmd=[sys.executable,"-m","saddle.remote"]
            subprocess.run([*cmd,"issue","127.0.0.1","::1"],check=True)
            p=subprocess.Popen([*cmd,"serve"],stdout=subprocess.PIPE)
            try:
                for _ in range(3):
                    assert p.stdout.readline()
                check(home()/"remote")
            finally:
                p.terminate()
                p.wait()

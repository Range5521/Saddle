"""Explicit, mutually authenticated TLS front end to the local Saddle server."""
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
from pathlib import Path
from threading import Thread, BoundedSemaphore
import json
import secrets
import socket
import ssl
import sys

from .store import home, connect

PORT = 18443


def issue(folder, hosts):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization as ser
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID as Usage

    ips = [ip_address(host) for host in hosts]
    if not ips or any(ip.is_unspecified or ip.is_multicast for ip in ips):
        raise ValueError("Specify individual addresses")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    now = datetime.now(timezone.utc)

    def cert(title, purpose=None):
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, title)])
        builder = (x509.CertificateBuilder().subject_name(name)
                   .issuer_name(ca.subject if purpose else name).public_key(key.public_key())
                   .serial_number(x509.random_serial_number()).not_valid_before(now-timedelta(minutes=5))
                   .not_valid_after(now+timedelta(days=90))
                   .add_extension(x509.BasicConstraints(ca=not purpose,path_length=None if purpose else 0),True)
                   .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False)
                   .add_extension(x509.KeyUsage(True,False,False,False,False,not purpose,not purpose,None,None),True))
        if purpose:
            builder = builder.add_extension(x509.ExtendedKeyUsage([purpose]),False).add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),False)
        if purpose == Usage.SERVER_AUTH:
            builder = builder.add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip) for ip in ips]),False)
        return key, builder.sign(ca_key if purpose else key, hashes.SHA256())

    ca_key, ca = cert("Saddle private access")
    server_key, server = cert("Saddle",Usage.SERVER_AUTH)
    client_key, client = cert("Saddle administrator",Usage.CLIENT_AUTH)
    password = secrets.token_urlsafe(18)
    (folder/"ca.cer").write_bytes(ca.public_bytes(ser.Encoding.DER))
    (folder/"server.pem").write_bytes(server_key.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.PKCS8,
        ser.NoEncryption())+server.public_bytes(ser.Encoding.PEM))
    (folder/"client.p12").write_bytes(pkcs12.serialize_key_and_certificates(b"Saddle",client_key,client,[ca],
        ser.BestAvailableEncryption(password.encode())))
    (folder/"password.txt").write_text(password)
    (folder/"hosts.json").write_text(json.dumps([str(i) for i in ips]))


class Gateway(ThreadingHTTPServer):
    def __init__(self, host, context):
        self.address_family = socket.AF_INET6 if ":" in host else socket.AF_INET
        self.context = context
        self.slots = BoundedSemaphore(16)
        self.origin = "https://" + ("["+host+"]" if ":" in host else host) + ":" + str(PORT)
        super().__init__((host,PORT), Proxy)

    def process_request(self, request, addr):
        if not self.slots.acquire(False):
            return self.close_request(request)
        super().process_request(request, addr)

    def process_request_thread(self, request, addr):
        try:
            request.settimeout(8)
            with self.context.wrap_socket(request, server_side=True) as conn:
                self.finish_request(conn, addr)
                conn.settimeout(1)
                conn.unwrap().close()
        except OSError:
            request.close()
        finally:
            self.slots.release()


class Proxy(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def forward(self):
        srv = self.server
        if self.headers.get_all("Host") != [srv.origin[8:]] or self.headers.get("Transfer-Encoding"):
            return self.send_error(400)
        headers = {}
        body = None
        if self.command=="POST":
            if self.headers.get_content_type()!="application/json":
                return self.send_error(415)
            lengths = self.headers.get_all("Content-Length",[])
            if len(lengths)!=1 or not lengths[0].isdigit() or len(lengths[0])>7 or not 0<int(lengths[0])<=1000000:
                return self.send_error(400)
            body = self.rfile.read(int(lengths[0]))
            if len(body)!=int(lengths[0]):
                return self.send_error(400)
            if self.path!="/api" or self.headers.get_all("Origin") != [srv.origin]:
                return self.send_error(403)
            headers = {"Origin":f"http://127.0.0.1:{srv.port}","X-Key":srv.key}
        elif self.path not in ("/","/review","/app.js","/app.css","/logo.svg"):
            return self.send_error(404)
        upstream = HTTPConnection("127.0.0.1",srv.port,timeout=90)
        try:
            upstream.request(self.command,self.path,body,headers)
            response = upstream.getresponse()
            data = response.read()
            self.send_response(response.status)
            for field in ("Content-Type","Content-Security-Policy","Cache-Control","X-Frame-Options","X-Content-Type-Options"):
                if response.getheader(field):
                    self.send_header(field,response.getheader(field))
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        finally:
            upstream.close()

    do_GET = do_POST = forward


def start(folder):
    from .__main__ import serve
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.minimum_version = ssl.TLSVersion.TLSv1_2
    tls.load_cert_chain(folder/"server.pem")
    tls.load_verify_locations(cadata=(folder/"ca.cer").read_bytes())
    tls.verify_mode = ssl.CERT_REQUIRED
    with ExitStack() as stack:
        servers = [stack.enter_context(Gateway(str(ip_address(h)),tls))
                   for h in json.loads((folder/"hosts.json").read_text())]

        def ready(port,key):
            for s in servers:
                s.port,s.key = port,key
                Thread(target=s.serve_forever,daemon=True).start()
                stack.callback(s.shutdown)
                print(s.origin,flush=True)
            print("Loopback port",port,flush=True)

        serve(connect(), ready)


if __name__=="__main__":
    folder = home()/"remote"
    if sys.argv[1:2]==["issue"]:
        issue(folder, sys.argv[2:])
    elif sys.argv[1:]==["serve"]:
        start(folder)
    else:
        raise SystemExit("python -m saddle.remote issue IP... | serve")

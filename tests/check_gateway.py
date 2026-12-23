"""Run against the extracted Webjects-Server package with temporary local certificates."""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import http.client
import json
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
from urllib.request import urlopen

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID

from webjects.course import initialize
from webjects.transport import local_certificate
from webjects.website import archive, build


def proxy_certificate(folder):
    now = datetime.now(timezone.utc)
    ca = ec.generate_private_key(ec.SECP256R1())
    proxy = ec.generate_private_key(ec.SECP256R1())
    issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test gateway authority")])
    for name, key in (("ca", ca), ("proxy", proxy)):
        subject = issuer if key is ca else x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test proxy")])
        builder = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer)
                   .public_key(key.public_key()).serial_number(x509.random_serial_number())
                   .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(hours=1))
                   .add_extension(x509.BasicConstraints(ca=key is ca, path_length=None), critical=True))
        if key is proxy:
            builder = builder.add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False)
        cert = builder.sign(ca, hashes.SHA256())
        (folder/name).write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (folder/"proxy.key").write_bytes(proxy.private_bytes(serialization.Encoding.PEM,
                                     serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))


@contextmanager
def serve(module, *options):
    process = subprocess.Popen([sys.executable, "-B", "-m", "webjects." + module, *options, "--port", "0"],
                               stdout=subprocess.PIPE, text=True)
    try:
        yield process.stdout.readline().split()[-1]
    finally:
        process.terminate()
        process.wait()


with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    cert, key = local_certificate(folder)
    proxy_certificate(folder)
    context = ssl.create_default_context(cafile=str(cert))
    site = folder/"website.zip"
    site.write_bytes(archive(build(dict(name="Information",pages=[dict(title="Test page",slug="home",body="Hello")]))))
    with serve("website", site, "--cert",cert,"--key",key) as url:
        with urlopen(url+"/",context=context,timeout=5) as response:
            assert b"Test page" in response.read()
    db = folder/"test.db"
    initialize(db, "Test course", "prof")
    host = "helpdesk.socs.uoguelph.ca"
    origin = "https://" + host
    with serve("course",db,"--origin",origin,"--cert",cert,"--key",key,"--gateway-ca",folder/"ca") as url:
        def post(subject):
            conn = http.client.HTTPSConnection("127.0.0.1",int(url.rsplit(":",1)[1]),context=context,timeout=5)
            try:
                headers = {"Host":host,"Origin":origin,"Content-Type":"application/json"}
                if subject:
                    headers["X-Webjects-Subject"] = subject
                conn.request("POST","/course",json.dumps({"action":"read"}),headers)
                response = conn.getresponse()
                return response.status, response.read()
            finally:
                conn.close()

        try:
            post("prof")
        except (ssl.SSLError, ConnectionError):
            pass
        else:
            raise AssertionError("The backend must require a gateway client certificate")
        context.load_cert_chain(folder/"proxy",folder/"proxy.key")
        assert post(None)[0] == 403
        assert post("not-enrolled")[0] == 403
        code, data = post("prof")
        assert code == 200 and json.loads(data)["view"]["role"] == "instructor"
        print("Local HTTPS, gateway certificate, identity and enrollment checks passed")

"""HTTPS defaults to loopback. Waitress receives decrypted bytes over a private Unix socket."""
import asyncio
from contextlib import closing, suppress
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address
import os
from pathlib import Path
import socket
import ssl
from tempfile import TemporaryDirectory
from threading import Thread

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID
from waitress import create_server

HOST = "127.0.0.1"


def local_certificate(directory):
    directory.mkdir(mode=0o700, exist_ok=True)
    cert, key = directory / "loopback.crt", directory / "loopback.key"
    if cert.exists() or key.exists():
        return cert, key
    private = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Webjects local desktop")])
    now = datetime.now(timezone.utc)
    leaf = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(private.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=180))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address(HOST))]), False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False)
            .sign(private, hashes.SHA256()))
    with os.fdopen(os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(private.private_bytes(serialization.Encoding.PEM,
                                     serialization.PrivateFormat.PKCS8,
                                     serialization.NoEncryption()))
    cert.write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
    return cert, key


async def copy_stream(reader, writer):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()


class HTTPS:
    max_body = 1048577

    def __init__(self, app, port, cert, key, *, host=HOST, threads=1):
        self.threads = threads
        self.app = app
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.context.load_cert_chain(cert, key)
        self.listener = socket.socket()
        try:
            # Allow restarting a fixed listener while closed connections linger.
            if port and hasattr(socket, "SO_REUSEADDR") and os.name == "posix":
                self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.listener.bind((host, port))
            self.listener.listen()
        except BaseException:
            self.listener.close()
            raise
        self.origin = f"https://{host}:{self.listener.getsockname()[1]}"
        self.loop = None
        self.closing = False
        self.bridges = set()

    async def bridge(self, reader, writer):
        task = asyncio.current_task()
        self.bridges.add(task)
        task.add_done_callback(self.bridges.discard)
        try:
            upstream, backend = await asyncio.open_unix_connection(self.socket_path)
            with closing(backend):
                jobs = [asyncio.create_task(copy_stream(reader, backend)),
                        asyncio.create_task(copy_stream(upstream, writer))]
                try:
                    await asyncio.wait(jobs, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    for job in jobs:
                        job.cancel()
                    await asyncio.gather(*jobs, return_exceptions=True)
        except OSError:
            pass
        finally:
            writer.close()
            with suppress(OSError, TimeoutError):
                await asyncio.wait_for(writer.wait_closed(), 1)

    async def listen(self):
        self.stop = asyncio.Event()
        self.loop = asyncio.get_running_loop()
        async with await asyncio.start_server(self.bridge, sock=self.listener,
                                              ssl=self.context, ssl_handshake_timeout=5,
                                              ssl_shutdown_timeout=0.5):
            try:
                if not self.closing:
                    await self.stop.wait()
            finally:
                if self.bridges:
                    for task in self.bridges:
                        task.cancel()
                    await asyncio.gather(*self.bridges, return_exceptions=True)

    def serve_forever(self):
        with TemporaryDirectory(dir="/tmp", prefix="webjects-") as directory:
            self.socket_path = str(Path(directory) / "http.sock")
            server = create_server(self.app, unix_socket=self.socket_path, unix_socket_perms="600",
                                   url_scheme="https", threads=self.threads, max_request_body_size=self.max_body,
                                   asyncore_loop_timeout=0.1, channel_timeout=45)
            thread = Thread(target=server.run, daemon=True)
            thread.start()
            try:
                asyncio.run(self.listen())
            finally:
                self.loop = None
                server.task_dispatcher.shutdown(timeout=35)
                server.close()
                thread.join(2)

    def shutdown(self):
        self.closing = True
        if self.loop is not None:
            self.loop.call_soon_threadsafe(self.stop.set)

"""HTTPS for the phone page.

iPhone Safari only offers "Save to Photos" (the Web Share API) and keeping the screen awake on secure (https)
pages. There's no public certificate for a PC's address on a home network, so ShutterShuttle makes its own:
one per PC, kept in %APPDATA%\\ShutterShuttle\\tls and reused, so the phone only has to accept it once.
It can't sign other certificates (CA:FALSE), and it only names this PC's own addresses.
"""

from __future__ import annotations

import datetime
import ipaddress
import os
import re
import socket
import ssl

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from . import config

TLS_DIR = os.path.join(os.path.dirname(config.CONFIG_PATH), "tls")
CERT_PATH = os.path.join(TLS_DIR, "cert.pem")
KEY_PATH = os.path.join(TLS_DIR, "key.pem")
VALID_DAYS = 397          # total lifetime; Apple rejects TLS certificates valid for more than 398 days
RENEW_BEFORE_DAYS = 30


def _host_names() -> list[str]:
    host = socket.gethostname()
    names = ["localhost"]
    if re.fullmatch(r"[A-Za-z0-9-]{1,63}", host):
        names += [host, f"{host}.local"]
    return names


def _still_good(ips: list[str]) -> bool:
    try:
        with open(CERT_PATH, "rb") as f:
            cert = x509.load_pem_x509_certificate(f.read())
        if not os.path.exists(KEY_PATH):
            return False
    except (OSError, ValueError):
        return False
    left = cert.not_valid_after_utc - datetime.datetime.now(datetime.timezone.utc)
    if left < datetime.timedelta(days=RENEW_BEFORE_DAYS):
        return False
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        return False
    covered = {str(ip) for ip in san.get_values_for_type(x509.IPAddress)}
    return all(ip in covered for ip in ips)


def ensure_certificate(ips: list[str]) -> tuple[str, str]:
    """Return (cert, key) paths, making a new certificate only if needed (missing, expiring or new address)."""
    if _still_good(ips):
        return CERT_PATH, KEY_PATH
    os.makedirs(TLS_DIR, exist_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    host = socket.gethostname()
    name = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, f"ShutterShuttle on {host}"[:64]),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "ShutterShuttle (made on this PC)"),
    ])
    addresses = []
    for ip in [*ips, "127.0.0.1"]:
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if addr not in addresses:
            addresses.append(addr)
    alt_names = [x509.DNSName(n) for n in _host_names()] + [x509.IPAddress(a) for a in addresses]
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=VALID_DAYS - 1))
        .add_extension(x509.SubjectAlternativeName(alt_names), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False,
                                     data_encipherment=False, key_agreement=False, key_cert_sign=False,
                                     crl_sign=False, encipher_only=False, decipher_only=False), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA256())
    )
    with open(KEY_PATH, "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption()))
    with open(CERT_PATH, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    return CERT_PATH, KEY_PATH


def server_context(ips: list[str]) -> ssl.SSLContext:
    cert, key = ensure_certificate(ips)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert, key)
    return ctx

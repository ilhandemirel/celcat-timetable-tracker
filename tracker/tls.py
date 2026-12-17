"""Repair an incomplete TLS certificate chain without turning verification off.

Some servers send only their own (leaf) certificate and leave out the
intermediate certificate that links it to a trusted root. Browsers hide the
problem: they read the leaf's Authority Information Access (AIA) extension,
download the missing intermediate from its "CA Issuers" URL and carry on.
Python's ssl module and OpenSSL do not, so `requests` fails with
CERTIFICATE_VERIFY_FAILED.

This module does what a browser does. It downloads the intermediates named in
the AIA extension and writes a CA bundle made of the normal trusted roots
(certifi) plus those intermediates. Verification stays fully on: a downloaded
certificate is only useful if it chains up to a root that was already trusted,
so a tampered or wrong intermediate simply fails verification.
"""

from __future__ import annotations

import ssl
import tempfile
from pathlib import Path
from typing import Callable

import certifi
import requests
from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding, pkcs7
from cryptography.x509.oid import AuthorityInformationAccessOID, ExtensionOID

Downloader = Callable[[str], bytes]


def load_certificates(data: bytes) -> list[x509.Certificate]:
    """Read certificates in any format CAs publish them in: PEM, DER or PKCS#7 (.p7c)."""
    if b"-----BEGIN PKCS7" in data:
        return pkcs7.load_pem_pkcs7_certificates(data)
    if b"-----BEGIN CERTIFICATE" in data:
        return x509.load_pem_x509_certificates(data)
    try:
        return [x509.load_der_x509_certificate(data)]
    except ValueError:
        return pkcs7.load_der_pkcs7_certificates(data)


def ca_issuer_urls(cert: x509.Certificate) -> list[str]:
    """URLs in the certificate's AIA extension where its issuer certificate can be downloaded."""
    try:
        aia = cert.extensions.get_extension_for_oid(ExtensionOID.AUTHORITY_INFORMATION_ACCESS).value
    except x509.ExtensionNotFound:
        return []
    return [d.access_location.value for d in aia if d.access_method == AuthorityInformationAccessOID.CA_ISSUERS]


def fetch_intermediates(leaf: x509.Certificate, download: Downloader, max_depth: int = 4) -> list[x509.Certificate]:
    """Walk up the chain through AIA links, collecting every issuer certificate found."""
    found: list[x509.Certificate] = []
    todo, seen = [leaf], set()
    for _ in range(max_depth):
        nxt = []
        for cert in todo:
            if cert.issuer == cert.subject:          # self-signed: reached a root
                continue
            for url in ca_issuer_urls(cert):
                if url in seen:
                    continue
                seen.add(url)
                for issuer in load_certificates(download(url)):
                    found.append(issuer)
                    nxt.append(issuer)
        if not nxt:
            break
        todo = nxt
    return found


def _http_get(url: str) -> bytes:
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    return response.content


def build_ca_bundle(host: str, port: int = 443, download: Downloader = _http_get, dest: Path | None = None) -> Path:
    """Write certifi's roots + the server's missing intermediates to a PEM file and return its path.

    The leaf is read without verification only to learn where its issuer lives;
    the real connection is still verified against the resulting bundle.
    """
    leaf = x509.load_pem_x509_certificate(ssl.get_server_certificate((host, port)).encode())
    intermediates = fetch_intermediates(leaf, download)
    if not intermediates:
        raise RuntimeError(f"{host}: certificate chain is incomplete and no CA Issuers URL could fill it")
    dest = dest or Path(tempfile.gettempdir()) / f"{host}-ca-bundle.pem"
    pem = b"".join(c.public_bytes(Encoding.PEM) for c in intermediates)
    dest.write_bytes(Path(certifi.where()).read_bytes() + b"\n" + pem)
    return dest

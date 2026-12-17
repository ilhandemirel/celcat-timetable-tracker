"""Simulate a server that forgets to send its intermediate certificate."""

import datetime as dt

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, pkcs7
from cryptography.x509.oid import AuthorityInformationAccessOID, NameOID
from cryptography.x509.verification import PolicyBuilder, Store, VerificationError

from tracker.tls import ca_issuer_urls, fetch_intermediates, load_certificates

HOST = "celcat.example.test"
AIA_URL = "http://ca.example.test/intermediate.crt"


def make_cert(subject, issuer, issuer_key, *, ca, aia=None, san=None):
    key = ec.generate_private_key(ec.SECP256R1())
    now = dt.datetime.now(dt.UTC)
    builder = (x509.CertificateBuilder()
               .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, subject)]))
               .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, issuer)]))
               .public_key(key.public_key()).serial_number(x509.random_serial_number())
               .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=30))
               .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
               .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=ca, crl_sign=ca, content_commitment=False,
                                            key_encipherment=False, data_encipherment=False, key_agreement=False,
                                            encipher_only=False, decipher_only=False), critical=True)
               .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False))
    if issuer_key is not None:
        builder = builder.add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_key.public_key()), critical=False)
    if not ca:
        builder = builder.add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
    if aia:
        builder = builder.add_extension(x509.AuthorityInformationAccess([
            x509.AccessDescription(AuthorityInformationAccessOID.CA_ISSUERS, x509.UniformResourceIdentifier(aia))]), critical=False)
    if san:
        builder = builder.add_extension(x509.SubjectAlternativeName([x509.DNSName(san)]), critical=False)
    return key, builder.sign(issuer_key or key, hashes.SHA256())


@pytest.fixture(scope="module")
def chain():
    root_key, root = make_cert("Test Root CA", "Test Root CA", None, ca=True)
    inter_key, inter = make_cert("Test Intermediate CA", "Test Root CA", root_key, ca=True)
    _, leaf = make_cert(HOST, "Test Intermediate CA", inter_key, ca=False, aia=AIA_URL, san=HOST)
    return root, inter, leaf


def verifier(root):
    return PolicyBuilder().store(Store([root])).build_server_verifier(x509.DNSName(HOST))


def test_incomplete_chain_fails_verification(chain):
    root, _, leaf = chain
    with pytest.raises(VerificationError):
        verifier(root).verify(leaf, [])


def test_intermediate_found_via_aia_completes_the_chain(chain):
    root, inter, leaf = chain
    assert ca_issuer_urls(leaf) == [AIA_URL]
    downloads = {AIA_URL: inter.public_bytes(Encoding.DER)}
    found = fetch_intermediates(leaf, downloads.__getitem__)
    assert found == [inter]
    verifier(root).verify(leaf, found)        # verification with the trusted root still passes


def test_wrong_intermediate_does_not_help(chain):
    root, _, leaf = chain
    _, impostor = make_cert("Test Intermediate CA", "Someone Else", None, ca=True)
    found = fetch_intermediates(leaf, lambda url: impostor.public_bytes(Encoding.DER))
    with pytest.raises(VerificationError):
        verifier(root).verify(leaf, found)


@pytest.mark.parametrize("encode", [
    lambda c: c.public_bytes(Encoding.PEM),
    lambda c: c.public_bytes(Encoding.DER),
    lambda c: pkcs7.serialize_certificates([c], Encoding.DER),
    lambda c: pkcs7.serialize_certificates([c], Encoding.PEM),
])
def test_certificate_formats(chain, encode):
    _, inter, _ = chain
    assert load_certificates(encode(inter)) == [inter]

"""Test the crawler's HTTP client: TLS stays on and trusts the bundled intermediate certificate."""

import ssl

from ingestion.crawler.client import INTERMEDIATE_CERT, build_ssl_context


# The bundled certificate is a real, parseable PEM file.
def test_bundled_intermediate_certificate_is_valid_pem():
    pem = INTERMEDIATE_CERT.read_text()
    assert pem.startswith("-----BEGIN CERTIFICATE-----")
    assert ssl.PEM_cert_to_DER_cert(pem)


# Verification is never switched off, and the bundled CA is added to the trusted ones.
def test_ssl_context_verifies_certificates_and_trusts_the_intermediate():
    context = build_ssl_context()
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True
    subjects = [cert["subject"] for cert in context.get_ca_certs()]
    assert any("Sectigo Public Server Authentication CA OV R36" in str(s) for s in subjects)

"""The crawler's HTTP client. iitj.ac.in does not send its intermediate certificate (D-030),
so we add the public Sectigo intermediate to the trusted list. Verification stays on."""

import ssl
from pathlib import Path

import certifi
import httpx

INTERMEDIATE_CERT = (
    Path(__file__).resolve().parents[3] / "data" / "certs" / "sectigo-ov-r36-intermediate.crt"
)


# Standard trusted roots plus the one intermediate certificate the site forgets to send.
def build_ssl_context() -> ssl.SSLContext:
    context = ssl.create_default_context(cafile=certifi.where())
    context.load_verify_locations(cadata=INTERMEDIATE_CERT.read_text())
    return context


# Create the shared async client used by one crawl run.
def build_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(verify=build_ssl_context())

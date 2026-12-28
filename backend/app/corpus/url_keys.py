"""One key for all addresses of a page: `www.`, letter case, a slash or `?lg=en` change nothing.

A key is only for comparing. Always cite an address that was really stored.
"""

import re
from urllib.parse import parse_qsl, urlencode, urlsplit

MAIN_HOST = "iitj.ac.in"  # its server ignores the letter case of a path
LANGUAGE_PARAMETERS = {"lg", "ln"}
HINDI_PATH = re.compile(r"/hi(?=/|$)", re.IGNORECASE)


# The key of an address.
def url_key(url: str) -> str:
    parts = urlsplit(url)
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path.rstrip("/")
    if host == MAIN_HOST:
        path = path.lower()
    query = urlencode(sorted(filter(None, map(_kept_parameter, parse_qsl(parts.query)))))
    return f"{host}{path}?{query}" if query else f"{host}{path}"


# The key of the English page of a Hindi address, or None when the address is not Hindi.
def english_key(url: str) -> str | None:
    parts = urlsplit(url)
    parameters = parse_qsl(parts.query)
    english = [pair for pair in parameters if not _is_hindi_parameter(pair)]
    if len(english) == len(parameters) and not HINDI_PATH.search(parts.path):
        return None
    path = HINDI_PATH.sub("/en", parts.path)
    return url_key(parts._replace(path=path, query=urlencode(english)).geturl())


# Parameters that only repeat the default language or say how the page was opened are left out.
def _kept_parameter(pair: tuple[str, str]) -> tuple[str, str] | None:
    name, value = pair
    if name == "ep" or (name in LANGUAGE_PARAMETERS and value.lower() == "en"):
        return None
    return (name, value.lower()) if name == "dept" else pair


def _is_hindi_parameter(pair: tuple[str, str]) -> bool:
    return pair[0] in LANGUAGE_PARAMETERS and pair[1].lower() == "hi"

"""Facts read from a URL alone: upload month, slug and id of a gallery file."""

import re
from dataclasses import dataclass
from datetime import date
from pathlib import PurePosixPath
from urllib.parse import unquote, urlparse

GALLERY_PATH = re.compile(r"/PageImages/Gallery/(\d{2})-(\d{4})/")
TRAILING_ID = re.compile(r"^(?P<slug>.+)-(?P<file_id>\d{10,})$")


@dataclass
class UrlInfo:
    """What the URL tells us: when a gallery file was uploaded, its name and its id."""

    uploaded: date | None
    slug: str
    file_id: str | None


# Decode a URL: gallery files are /PageImages/Gallery/MM-YYYY/<slug>-<id>.<ext>.
def decode_url(url: str) -> UrlInfo:
    path = unquote(urlparse(url).path)
    stem = PurePosixPath(path).stem
    month = GALLERY_PATH.search(path)
    uploaded = None
    if month and 1 <= int(month.group(1)) <= 12:
        uploaded = date(int(month.group(2)), int(month.group(1)), 1)
    with_id = TRAILING_ID.match(stem)
    if with_id:
        return UrlInfo(uploaded, with_id.group("slug"), with_id.group("file_id"))
    return UrlInfo(uploaded, stem, None)

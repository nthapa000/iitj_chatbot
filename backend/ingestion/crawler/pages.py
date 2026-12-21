"""Checks on a downloaded HTML page: the site's fake 404 and its login redirect."""

import re
from enum import StrEnum

LOGIN_MARKER = "###147852369$$$_RedirectToLoginPage_%%%963258741!!!"
TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
TAGS = re.compile(r"<[^>]+>")
SOFT_404_TITLE = "Error..."
# Every normal page hides the marker in two spans; a real redirect page has next to no text.
LOGIN_PAGE_MAX_TEXT_CHARS = 200


class PageProblem(StrEnum):
    """Why a page with status 200 must not be stored."""

    LOGIN = "login"
    SOFT_404 = "soft_404"


# True when the marker is present and, once tags and the marker are removed, little text is left.
def _is_login_redirect(html: str) -> bool:
    if LOGIN_MARKER not in html:
        return False
    text = TAGS.sub(" ", html.replace(LOGIN_MARKER, ""))
    return len(" ".join(text.split())) <= LOGIN_PAGE_MAX_TEXT_CHARS


# iitj.ac.in answers an unknown path with status 200 and a page titled "Error...".
def page_problem(html: str) -> PageProblem | None:
    if _is_login_redirect(html):
        return PageProblem.LOGIN
    title = TITLE.search(html)
    if title and title.group(1).strip() == SOFT_404_TITLE:
        return PageProblem.SOFT_404
    return None

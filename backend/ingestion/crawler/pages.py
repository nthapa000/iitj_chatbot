"""Checks on a downloaded HTML page: the site's fake 404 and its login redirect."""

import re
from enum import StrEnum

LOGIN_MARKER = "###147852369$$$_RedirectToLoginPage_%%%963258741!!!"
TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
SOFT_404_TITLE = "Error..."


class PageProblem(StrEnum):
    """Why a page with status 200 must not be stored."""

    LOGIN = "login"
    SOFT_404 = "soft_404"


# iitj.ac.in answers an unknown path with status 200 and a page titled "Error...".
def page_problem(html: str) -> PageProblem | None:
    if LOGIN_MARKER in html:
        return PageProblem.LOGIN
    title = TITLE.search(html)
    if title and title.group(1).strip() == SOFT_404_TITLE:
        return PageProblem.SOFT_404
    return None

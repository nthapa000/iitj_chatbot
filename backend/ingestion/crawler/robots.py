"""robots.txt parsing that ignores the HTML error page iitj.ac.in serves in its place."""

from urllib.robotparser import RobotFileParser


# Parse a robots.txt response; return None when it holds no rules (missing, or an HTML page).
def parse_robots(content_type: str, text: str) -> RobotFileParser | None:
    looks_like_html = "html" in content_type.lower() or "<html" in text[:500].lower()
    if looks_like_html or not text.strip():
        return None
    rules = RobotFileParser()
    rules.parse(text.splitlines())
    return rules

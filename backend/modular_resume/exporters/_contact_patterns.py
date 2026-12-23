"""Finds contact details inside other text, to warn before it is shared."""

import re

EMAIL = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(
    r"(?<![\w.$/-])(?:\+\d{1,3}[ .-]?(?:\(\d{1,4}\)|\d{1,4})(?:[ .-]?\d{2,4}){2,3}"  # +44 20 7946 0958
    r"|\(\d{3}\) ?\d{3}[ .-]?\d{4}|\d{3}[ .-]\d{3}[ .-]\d{4}|\d{10})(?![\w-])"
)
# 'ASP.NET' and 'Socket.io' are skills, so the less certain endings need a path.
URL = re.compile(
    r"(?<![\w@.])(?:(?:https?://|www\.)[^\s|,;)]+"
    r"|(?:[a-z0-9-]+\.)+(?:(?:com|org|edu|gov)\b(?:/[^\s|,;)]*)?|[a-z]{2,6}/[^\s|,;)]+))(?!@)",
    re.IGNORECASE,
)

"""
Asks GitHub whether a newer Playvior release has been published.

The request carries nothing about the user or their Plex account. Nothing is
downloaded or installed; the caller only learns the newer version number.
"""

import re

import requests

LATEST_RELEASE_API = "https://api.github.com/repos/animizm/Playvior/releases/latest"
RELEASES_PAGE = "https://github.com/animizm/Playvior/releases/latest"


def _parse_version(text):
    """(major, minor, patch) for "1.2.3" or "v1.2.3", otherwise None."""
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(text).strip())
    return tuple(int(part) for part in match.groups()) if match else None


def newer_release(current, timeout=5):
    """The latest released version if it is newer than `current`, else None.

    Any problem (offline, rate limited, unexpected reply) also gives None:
    a failed update check is never worth bothering the user about.
    """
    try:
        response = requests.get(
            LATEST_RELEASE_API,
            headers={"Accept": "application/vnd.github+json", "User-Agent": "Playvior"},
            # A do-nothing auth stops requests adding any login it finds for
            # this host in the user's netrc file.
            auth=lambda request: request,
            timeout=timeout,
        )
        response.raise_for_status()
        latest = _parse_version(response.json()["tag_name"])
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return None
    installed = _parse_version(current)
    if latest is None or installed is None or latest <= installed:
        return None
    return ".".join(str(part) for part in latest)

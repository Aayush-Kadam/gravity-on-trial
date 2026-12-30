"""Allowlisted source acquisition without trusting manifest URL paths."""
from urllib.request import HTTPRedirectHandler, build_opener, Request

OFFICIAL_SOURCES = {
    "https://astroweb.case.edu/SPARC/SPARC_Lelli2016c.mrt",
    "https://astroweb.case.edu/SPARC/MassModels_Lelli2016c.mrt",
    "https://astroweb.case.edu/SPARC/Rotmod_LTG.zip",
}


def official_filename(url: str) -> str:
    if url not in OFFICIAL_SOURCES:
        raise RuntimeError("Source is not an approved SPARC HTTPS URL")
    return url.rsplit("/", 1)[1]


class OfficialRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Prevent an approved source from being redirected to an unapproved origin
        # or scheme before any redirected request is sent.
        official_filename(newurl)
        if newurl != req.full_url:
            raise RuntimeError("Unexpected redirect from approved SPARC source")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_official(url: str, timeout: float = 30):
    official_filename(url)
    return build_opener(OfficialRedirectHandler()).open(Request(url), timeout=timeout)

"""Tiny HTTP helper."""
import urllib.request
from .config import CONFIG

def _prepare_url(url):
    if url.startswith("http"):
        return url
    return CONFIG["base_url"].rstrip("/") + "/" + url.lstrip("/")

def build_headers(token, user_agent="fetchkit"):
    return {"Authorization": f"Bearer {token}", "User-Agent": user_agent}

def get(url, timeout=30, retries=3):
    """Fetch a URL, retrying on failure."""
    url = _prepare_url(url)
    last_error = None
    for _ in range(retries):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp:
                return resp.read()
        except OSError as err:
            last_error = err
    raise last_error

def post(url, data, timeout=30):
    req = urllib.request.Request(_prepare_url(url), data=data, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()

def download(url, dest, chunk_size=8192):
    with urllib.request.urlopen(_prepare_url(url)) as resp, open(dest, "wb") as f:
        while chunk := resp.read(chunk_size):
            f.write(chunk)

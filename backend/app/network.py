"""Server network policy shared by requests, scheduler jobs and worker calls."""
import os

from fastapi import HTTPException
import httpx

BLOCKED = "Local-only mode is enabled on this host. External requests are disabled."
WEB_TOOLS = frozenset({"web_search", "fetch_webpage", "extract_webpage_content", "browse_links",
                       "search_news", "search_images", "query_apis", "download_files"})


def mode() -> str:
    value = os.getenv("WORKBENCH_NETWORK_MODE", "connected").strip().lower()
    if value not in {"connected", "local-only"}:
        raise RuntimeError("Set WORKBENCH_NETWORK_MODE to connected or local-only.")
    return value


def local_only() -> bool:
    return mode() == "local-only"


def require_connected() -> None:
    if local_only():
        raise HTTPException(403, BLOCKED)


def web_client(**kwargs) -> httpx.Client:
    require_connected()
    return httpx.Client(**kwargs)


def inference_options(base_url: str, timeout: float) -> dict:
    if not local_only():
        return {}
    url = httpx.URL(base_url)
    if (url.scheme not in {"http", "https"} or url.host not in {"localhost", "127.0.0.1", "::1"}
            or url.userinfo):
        raise ValueError(BLOCKED)
    return {"http_client": httpx.Client(timeout=timeout, trust_env=False, follow_redirects=False)}


def runtime_url(host: str, port: int, path: str) -> str:
    if local_only() and host not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError(BLOCKED)
    address = f"[{host}]" if ":" in host else host
    return f"http://{address}:{port}{path}"

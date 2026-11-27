"""Live Fenn marketplace HTTP client (Convex REST), avatar image cache, and local scanner."""

from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import re
import urllib.error
import urllib.parse
import urllib.request

from .models import (
    InstalledPlugin,
    MarketplacePlugin,
    PluginDetail,
    SchemaMismatchError,
    parse_catalog_list,
    parse_plugin_detail,
)


CONVEX_QUERY_URL = "https://famous-eel-422.eu-west-1.convex.cloud/api/query"
FENN_PLUGINS_URL = "https://fenn.click/plugins"
_USER_AGENT = "Fenn-Plugin-Installer/1.0"
_ALLOWED_AVATAR_HOSTS = ("avatars.githubusercontent.com", "fenn.click")


class NetworkError(OSError):
    """Raised when the marketplace cannot be reached transiently (network/DNS/5xx)."""


def default_plugins_dir() -> Path:
    """Returns the default Fenn plugins folder under `%APPDATA%`."""
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "Fenn" / "plugins"
    return Path.home() / "AppData" / "Roaming" / "Fenn" / "plugins"


def _unwrap_convex(raw_bytes: bytes, path: str):
    try:
        doc = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SchemaMismatchError(f"Non-JSON response for {path}") from exc

    if not isinstance(doc, dict):
        raise SchemaMismatchError(f"Unexpected root response type for {path}")

    status = doc.get("status")
    if status == "error":
        msg = str(doc.get("errorMessage") or "")
        # Missing Convex function or validation failure indicates website API/schema drift.
        raise SchemaMismatchError(f"Marketplace endpoint error on {path}: {msg}")
    if status != "success" or "value" not in doc:
        raise SchemaMismatchError(f"Missing Convex 'value' envelope on {path}")
    return doc["value"]


class ConvexMarketplaceClient:
    """Queries live approved plugins and plugin details directly from Fenn's Convex backend."""

    def __init__(self, endpoint: str = CONVEX_QUERY_URL, timeout: float = 12.0) -> None:
        self.endpoint = endpoint
        self.timeout = timeout

    def _query(self, path: str, args: dict):
        body = json.dumps({"path": path, "args": args, "format": "json"}).encode("utf-8")
        req = urllib.request.Request(
            self.endpoint,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": _USER_AGENT,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                if resp.status >= 400:
                    raise NetworkError(f"HTTP {resp.status}")
                return _unwrap_convex(resp.read(), path)
        except urllib.error.HTTPError as exc:
            raw = exc.read() if hasattr(exc, "read") else b""
            # 400/404/422 from Convex HTTP API indicates the function path or schema changed.
            if exc.code in (400, 404, 422):
                raise SchemaMismatchError(f"HTTP {exc.code} from {path}") from exc
            try:
                _unwrap_convex(raw, path)
            except SchemaMismatchError:
                raise
            raise NetworkError(f"HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise NetworkError(str(exc)) from exc

    def list_approved(self) -> list[MarketplacePlugin]:
        """Fetches the live approved marketplace catalogue and validates its schema."""
        value = self._query("plugins:listApproved", {})
        return parse_catalog_list(value)

    def get_by_slug(self, slug: str) -> PluginDetail:
        """Fetches full live detail metadata and install URI for `slug`."""
        value = self._query("plugins:getBySlug", {"slug": slug})
        if value is None:
            raise NetworkError(f"Plugin '{slug}' is currently unlisted or unavailable")
        return parse_plugin_detail(value)


def _format_avatar_url(raw_url: str, size: int = 48) -> str:
    if "githubusercontent.com" in raw_url and "s=" not in raw_url:
        sep = "&" if "?" in raw_url else "?"
        return f"{raw_url}{sep}s={size}"
    return raw_url


class AvatarCache:
    """Downloads and caches developer avatar images inside `FENN_DATA_DIR/avatars`."""

    def __init__(self, data_dir: str | Path) -> None:
        self.avatar_dir = Path(data_dir) / "avatars"
        self.avatar_dir.mkdir(parents=True, exist_ok=True)
        self._failed: set[str] = set()

    def count(self) -> int:
        """Counts cached avatar files currently stored on disk."""
        try:
            return sum(1 for p in self.avatar_dir.iterdir() if p.is_file() and p.suffix == ".img")
        except OSError:
            return 0

    def clear(self) -> int:
        """Removes cached avatar image files from disk and resets transient failures."""
        self._failed.clear()
        removed = 0
        try:
            for item in self.avatar_dir.iterdir():
                if item.is_file():
                    try:
                        item.unlink()
                        removed += 1
                    except OSError:
                        pass
        except OSError:
            pass
        return removed

    def get_cached(self, raw_url: str | None) -> str | None:
        """Returns cached image path on disk without performing network I/O."""
        if not raw_url:
            return None
        path = self._target_path(raw_url)
        try:
            if path.is_file() and path.stat().st_size >= 64:
                return str(path)
        except OSError:
            return None
        return None

    def fetch(self, raw_url: str | None, timeout: float = 8.0) -> str | None:
        """Downloads and caches an avatar safely if the host is trusted."""
        if not raw_url or raw_url in self._failed:
            return self.get_cached(raw_url)
        existing = self.get_cached(raw_url)
        if existing:
            return existing

        parsed_host = urllib.parse.urlparse(raw_url).hostname or ""
        if not any(parsed_host == h or parsed_host.endswith("." + h) for h in _ALLOWED_AVATAR_HOSTS):
            return None

        url = _format_avatar_url(raw_url, size=48)
        req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read(512 * 1024)
        except OSError:
            self._failed.add(raw_url)
            return None

        if not (data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")):
            self._failed.add(raw_url)
            return None

        target = self._target_path(raw_url)
        tmp = target.with_suffix(".tmp")
        try:
            tmp.write_bytes(data)
            os.replace(tmp, target)
        except OSError:
            return None
        return str(target)

    def _target_path(self, raw_url: str) -> Path:
        digest = hashlib.sha1(raw_url.encode("utf-8")).hexdigest()[:14]
        return self.avatar_dir / f"{digest}.img"


def _parse_manifest_toml(text: str) -> dict:
    """Parses `plugin.toml` across Python 3.8 to 3.14 without external packages."""
    try:
        import tomllib  # Python 3.11+
        return tomllib.loads(text)
    except ImportError:
        pass

    out: dict = {}
    in_taskbar = False
    for raw_line in text.splitlines():
        line = re.sub(r"\s+#[^\"']*$", "", raw_line).strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            in_taskbar = line.strip("[] ").lower() == "taskbar"
            if in_taskbar:
                out.setdefault("taskbar", {})
            continue
        if in_taskbar or "=" not in line:
            continue
        key, val = (s.strip() for s in line.split("=", 1))
        if val in ("true", "false"):
            out[key] = val == "true"
            continue
        try:
            out[key] = ast.literal_eval(val)
        except (ValueError, SyntaxError):
            out[key] = val.strip("\"'")
    return out


def scan_installed_plugins(extra_dirs: list[Path] | None = None) -> dict[str, InstalledPlugin]:
    """Scans `%APPDATA%\\Fenn\\plugins` and `FENN_PLUGIN_PATH` folders for installed plugins."""
    roots: list[Path] = []
    if extra_dirs is not None:
        roots.extend(extra_dirs)
    else:
        roots.append(default_plugins_dir())
        for entry in (os.environ.get("FENN_PLUGIN_PATH") or "").split(os.pathsep):
            entry = entry.strip()
            if entry:
                roots.append(Path(entry))

    found: dict[str, InstalledPlugin] = {}
    for root in roots:
        if not root.is_dir():
            continue
        try:
            children = sorted(root.iterdir(), key=lambda p: p.name.lower())
        except OSError:
            continue
        for child in children:
            if child.name.startswith(".") or not child.is_dir():
                continue
            manifest_path = child / "plugin.toml"
            if not manifest_path.is_file():
                continue
            try:
                data = _parse_manifest_toml(manifest_path.read_text(encoding="utf-8", errors="ignore"))
            except Exception:
                continue
            pid = data.get("id")
            if not isinstance(pid, str) or not pid or pid in found:
                continue
            found[pid] = InstalledPlugin(
                plugin_id=pid,
                name=str(data.get("name") or pid),
                version=str(data.get("version") or "").lstrip("vV"),
                path=str(child),
                notch=bool(data.get("notch", True)),
                taskbar=isinstance(data.get("taskbar"), dict),
            )
    return found

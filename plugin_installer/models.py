"""Data structures, strict schema validation, sorting, and deep-link helpers."""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any
import urllib.parse


CATEGORIES = (
    "All",
    "Productivity",
    "System",
    "Media",
    "Developer",
    "Fun",
    "Other",
)
SURFACE_FILTERS = ("All", "Notch", "Taskbar")
PAGE_TABS = ("Store", "Installed", "Updates", "Settings")
POPUP_TABS = ("Store", "Trending", "Installed", "Updates")
SORT_MODES = ("Popular", "Trending", "Top Rated", "Installs", "Newest", "A-Z")
BAR_MODES = ("Standard", "Updates only", "Minimal")
SYNC_INTERVAL_CHOICES = (
    ("5m", 5),
    ("10m", 10),
    ("30m", 30),
    ("Manual", 0),
)

_VALID_CATEGORIES = frozenset(CATEGORIES[1:])
_TWO_WEEKS_MS = 14 * 86400 * 1000

_CATEGORY_FALLBACK_ICONS = {
    "Productivity": "check-square",
    "System": "cpu",
    "Media": "music-notes",
    "Developer": "code",
    "Fun": "game-controller",
    "Other": "puzzle-piece",
}


class SchemaMismatchError(ValueError):
    """Raised when the fenn.click marketplace payload no longer matches expected schema."""


@dataclass(frozen=True)
class MarketplacePlugin:
    """Normalised summary record from `plugins:listApproved`."""

    slug: str
    name: str
    icon: str
    version: str
    description: str
    details: str
    runtime: str
    category: str
    official: bool
    taskbar: bool
    notch: bool
    featured: int | None
    badge_label: str | None
    author_name: str
    author_avatar: str | None
    author_verified: bool
    author_handle: str | None
    score: float
    trend: float
    installs: int
    rating: float | None
    rating_count: int
    reviewed_at: int | None
    submitted_at: int
    updated_at: int | None
    repo_owner: str | None
    repo_name: str | None
    repo_url: str | None
    repo_path: str | None
    branch: str | None
    commit: str | None


@dataclass(frozen=True)
class PluginVersion:
    """Version changelog entry returned by `plugins:getBySlug`."""

    version: str
    at: int
    commit: str | None
    changes: str


@dataclass(frozen=True)
class RelatedPlugin:
    """Related plugin card from the same author."""

    slug: str
    name: str
    icon: str
    description: str
    installs: int
    rating: float | None
    rating_count: int


@dataclass(frozen=True)
class PluginDetail:
    """Detailed manifest and installation metadata from `plugins:getBySlug`."""

    plugin: MarketplacePlugin
    install_uri: str
    size: str
    mode: str
    interval: int | None
    run: tuple[str, ...]
    stars: int | None
    license_name: str | None
    toml_text: str
    installs_7d: int | None
    versions: tuple[PluginVersion, ...]
    more: tuple[RelatedPlugin, ...]


@dataclass(frozen=True)
class InstalledPlugin:
    """Locally installed Fenn plugin discovered from `%APPDATA%\\Fenn\\plugins`."""

    plugin_id: str
    name: str
    version: str
    path: str
    notch: bool
    taskbar: bool


@dataclass(frozen=True)
class PluginRowView:
    """View-ready record merging live marketplace info with local install state."""

    plugin: MarketplacePlugin
    installed: InstalledPlugin | None
    has_update: bool
    avatar_path: str | None
    install_uri: str | None


@dataclass(frozen=True)
class StoreSnapshot:
    """Immutable UI snapshot passed to all surface view builders."""

    all_plugins: list[PluginRowView]
    visible_plugins: list[PluginRowView]
    local_only_plugins: list[InstalledPlugin]
    total_count: int
    installed_count: int
    updates_count: int
    active_tab: str
    popup_tab: str
    category: str
    surface: str
    sort_mode: str
    search_query: str
    show_all: bool
    selected_slug: str | None
    selected_detail: PluginDetail | None
    selected_installed: InstalledPlugin | None
    selected_avatar_path: str | None
    loading: bool
    detail_loading: bool
    error_kind: str | None
    error_message: str | None
    fetched_at: float | None
    status_note: str | None
    check_updates: bool
    auto_sync: bool
    sync_interval_mins: int
    taskbar_enabled: bool
    taskbar_only_on_updates: bool
    bar_mode: str
    show_avatars: bool
    host_taskbar_available: bool
    avatar_cache_count: int
    plugins_dir_path: str


def sanitize_phosphor_icon(raw: str | None, category: str = "Other") -> str:
    """Normalises a Phosphor icon name to valid kebab-case with category fallback."""
    if isinstance(raw, str) and raw.strip():
        out: list[str] = []
        for idx, ch in enumerate(raw.strip()):
            if ch in "_ ":
                out.append("-")
            elif ch.isupper():
                if idx > 0 and out and out[-1] != "-":
                    out.append("-")
                out.append(ch.lower())
            elif ch.isalnum() or ch == "-":
                out.append(ch.lower())
        name = "".join(out).strip("-")
        if name:
            return name
    return _CATEGORY_FALLBACK_ICONS.get(category, "puzzle-piece")


def build_fenn_install_uri(
    slug: str,
    official: bool,
    repo_owner: str | None,
    repo_name: str | None,
    commit: str | None = None,
    branch: str | None = None,
    repo_path: str | None = None,
) -> str:
    """Builds the exact `fenn://install?...` deep link used by fenn.click."""
    if official or not repo_owner or not repo_name:
        return f"fenn://install?example={urllib.parse.quote(slug, safe='')}"
    params: list[tuple[str, str]] = [
        ("repo", f"{repo_owner}/{repo_name}"),
        ("id", slug),
    ]
    ref = commit or branch
    if ref:
        params.append(("ref", ref))
    if repo_path:
        params.append(("path", repo_path))
    return f"fenn://install?{urllib.parse.urlencode(params)}"


def parse_version_tuple(raw: str | None) -> tuple[int, ...]:
    """Extracts leading numeric version components for semantic comparison."""
    if not raw:
        return ()
    cleaned = raw.strip().lstrip("vV").split("-", 1)[0].split("+", 1)[0]
    nums: list[int] = []
    for part in cleaned.split("."):
        if part.isdigit():
            nums.append(int(part))
        else:
            break
    return tuple(nums)


def compare_versions(remote: str | None, local: str | None) -> bool:
    """Returns `True` when `remote` is strictly newer than `local`."""
    rt = parse_version_tuple(remote)
    lt = parse_version_tuple(local)
    if rt and lt:
        length = max(len(rt), len(lt))
        rt_p = rt + (0,) * (length - len(rt))
        lt_p = lt + (0,) * (length - len(lt))
        return rt_p > lt_p
    if remote and local:
        return remote.strip().lstrip("vV") != local.strip().lstrip("vV")
    return False


def _compute_badge(
    featured: int | None,
    reviewed_at: int | None,
    submitted_at: int,
    updated_at: int | None,
    now_ms: int,
) -> str | None:
    if featured is not None:
        return "Pick"
    fresh_anchor = reviewed_at if reviewed_at is not None else submitted_at
    if fresh_anchor and (now_ms - fresh_anchor) < _TWO_WEEKS_MS:
        return "New"
    if updated_at and (now_ms - updated_at) < _TWO_WEEKS_MS:
        return "Updated"
    return None


def _as_num(val: Any, default: float = 0.0) -> float:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    return default


def _as_int(val: Any, default: int = 0) -> int:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return int(val)
    return default


def parse_marketplace_plugin(raw: Any, now_ms: int | None = None) -> MarketplacePlugin:
    """Validates and normalises a single summary object from `plugins:listApproved`."""
    if not isinstance(raw, dict):
        raise SchemaMismatchError("Plugin entry must be an object")

    slug = raw.get("slug")
    name = raw.get("name")
    description = raw.get("description")
    if not isinstance(slug, str) or not slug.strip():
        raise SchemaMismatchError("Missing required string field 'slug'")
    if not isinstance(name, str) or not name.strip():
        raise SchemaMismatchError(f"Plugin '{slug}' missing required string field 'name'")
    if not isinstance(description, str):
        raise SchemaMismatchError(f"Plugin '{slug}' missing required string field 'description'")

    stats = raw.get("stats")
    if stats is None or not isinstance(stats, dict):
        raise SchemaMismatchError(f"Plugin '{slug}' missing required 'stats' object")

    if now_ms is None:
        now_ms = int(time.time() * 1000)

    category_raw = str(raw.get("category") or "Other")
    category = category_raw if category_raw in _VALID_CATEGORIES else "Other"
    official = bool(raw.get("official", False))
    featured_raw = raw.get("featured")
    featured = (
        int(featured_raw)
        if isinstance(featured_raw, (int, float)) and not isinstance(featured_raw, bool)
        else None
    )
    reviewed_at = _as_int(raw.get("reviewedAt"), 0) or None
    submitted_at = _as_int(raw.get("submittedAt"), 0)
    updated_at = _as_int(raw.get("updatedAt"), 0) or None

    dev = raw.get("dev") if isinstance(raw.get("dev"), dict) else {}
    if official:
        author_name = "Fenn team"
        author_avatar = None
        author_verified = True
        author_handle = None
    else:
        author_name = str(
            dev.get("name") or raw.get("repoOwner") or raw.get("submitterName") or "Community"
        )
        raw_avatar = dev.get("avatar") or raw.get("ownerAvatar")
        author_avatar = str(raw_avatar) if isinstance(raw_avatar, str) and raw_avatar.strip() else None
        author_verified = bool(dev.get("verified", False))
        raw_handle = dev.get("handle")
        author_handle = str(raw_handle) if isinstance(raw_handle, str) and raw_handle.strip() else None

    rating_val = stats.get("rating")
    rating = (
        float(rating_val)
        if isinstance(rating_val, (int, float)) and not isinstance(rating_val, bool)
        else None
    )

    return MarketplacePlugin(
        slug=slug.strip(),
        name=name.strip(),
        icon=sanitize_phosphor_icon(raw.get("icon"), category),
        version=str(raw.get("version") or "1.0.0").lstrip("vV"),
        description=description.strip(),
        details=str(raw.get("details") or "").strip(),
        runtime=str(raw.get("runtime") or "Python"),
        category=category,
        official=official,
        taskbar=bool(raw.get("taskbar", False)),
        notch=bool(raw.get("notch", True)),
        featured=featured,
        badge_label=_compute_badge(featured, reviewed_at, submitted_at, updated_at, now_ms),
        author_name=author_name,
        author_avatar=author_avatar,
        author_verified=author_verified,
        author_handle=author_handle,
        score=_as_num(stats.get("score")),
        trend=_as_num(stats.get("trend")),
        installs=max(0, _as_int(stats.get("installs"))),
        rating=rating,
        rating_count=max(0, _as_int(stats.get("ratingCount"))),
        reviewed_at=reviewed_at,
        submitted_at=submitted_at,
        updated_at=updated_at,
        repo_owner=str(raw["repoOwner"]) if isinstance(raw.get("repoOwner"), str) and raw.get("repoOwner") else None,
        repo_name=str(raw["repoName"]) if isinstance(raw.get("repoName"), str) and raw.get("repoName") else None,
        repo_url=str(raw["repoUrl"]) if isinstance(raw.get("repoUrl"), str) and raw.get("repoUrl") else None,
        repo_path=str(raw["repoPath"]) if isinstance(raw.get("repoPath"), str) and raw.get("repoPath") else None,
        branch=str(raw["branch"]) if isinstance(raw.get("branch"), str) and raw.get("branch") else None,
        commit=str(raw["commit"]) if isinstance(raw.get("commit"), str) and raw.get("commit") else None,
    )


def parse_catalog_list(payload: Any, now_ms: int | None = None) -> list[MarketplacePlugin]:
    """Validates and parses the full `plugins:listApproved` catalogue list."""
    if not isinstance(payload, list) or len(payload) == 0:
        raise SchemaMismatchError("Catalogue list is empty or unexpected type")
    return [parse_marketplace_plugin(item, now_ms=now_ms) for item in payload]


def parse_plugin_detail(raw: Any, now_ms: int | None = None) -> PluginDetail:
    """Validates and parses `plugins:getBySlug` manifest and version metadata."""
    plugin = parse_marketplace_plugin(raw, now_ms=now_ms)
    assert isinstance(raw, dict)

    run_raw = raw.get("run")
    if not plugin.official and (not plugin.repo_owner or not plugin.repo_name):
        raise SchemaMismatchError(f"Plugin '{plugin.slug}' missing repository coordinates for install")
    if run_raw is not None and (
        not isinstance(run_raw, list) or not all(isinstance(x, str) for x in run_raw)
    ):
        raise SchemaMismatchError(f"Plugin '{plugin.slug}' has unexpected 'run' format")

    install_uri = build_fenn_install_uri(
        slug=plugin.slug,
        official=plugin.official,
        repo_owner=plugin.repo_owner,
        repo_name=plugin.repo_name,
        commit=plugin.commit,
        branch=plugin.branch,
        repo_path=plugin.repo_path,
    )

    stats = raw.get("stats") or {}
    installs_7d = _as_int(stats.get("installs7d"), -1)
    versions_out: list[PluginVersion] = []
    for ver in raw.get("versions") or ():
        if isinstance(ver, dict) and isinstance(ver.get("version"), str):
            versions_out.append(
                PluginVersion(
                    version=ver["version"].lstrip("vV"),
                    at=_as_int(ver.get("at")),
                    commit=str(ver.get("commit")) if isinstance(ver.get("commit"), str) else None,
                    changes=str(ver.get("changes") or "").strip(),
                )
            )

    seen_more: set[str] = {plugin.slug}
    more_out: list[RelatedPlugin] = []
    for rel in raw.get("more") or ():
        if isinstance(rel, dict) and isinstance(rel.get("slug"), str) and isinstance(rel.get("name"), str):
            r_slug = rel["slug"].strip()
            if not r_slug or r_slug in seen_more:
                continue
            seen_more.add(r_slug)
            r_stats = rel.get("stats") if isinstance(rel.get("stats"), dict) else {}
            r_rat = r_stats.get("rating")
            more_out.append(
                RelatedPlugin(
                    slug=r_slug,
                    name=rel["name"],
                    icon=sanitize_phosphor_icon(rel.get("icon")),
                    description=str(rel.get("description") or ""),
                    installs=max(0, _as_int(r_stats.get("installs"))),
                    rating=float(r_rat) if isinstance(r_rat, (int, float)) else None,
                    rating_count=max(0, _as_int(r_stats.get("ratingCount"))),
                )
            )

    interval_val = raw.get("interval")
    stars_val = raw.get("stars")
    return PluginDetail(
        plugin=plugin,
        install_uri=install_uri,
        size=str(raw.get("size") or "small"),
        mode=str(raw.get("mode") or "live"),
        interval=int(interval_val) if isinstance(interval_val, (int, float)) else None,
        run=tuple(run_raw) if run_raw else (),
        stars=(
            int(stars_val)
            if isinstance(stars_val, (int, float)) and not isinstance(stars_val, bool)
            else None
        ),
        license_name=(
            str(raw["license"])
            if isinstance(raw.get("license"), str) and raw.get("license")
            else None
        ),
        toml_text=str(raw.get("toml") or "").strip(),
        installs_7d=installs_7d if installs_7d >= 0 else None,
        versions=tuple(versions_out),
        more=tuple(more_out),
    )


def sort_plugins(rows: list[PluginRowView], sort_mode: str) -> list[PluginRowView]:
    """Sorts catalogue rows using the ranking formulas from fenn.click."""
    if sort_mode == "A-Z":
        return sorted(rows, key=lambda r: (r.plugin.name.lower(), -r.plugin.submitted_at))
    if sort_mode == "Trending":
        return sorted(rows, key=lambda r: (-r.plugin.trend, -r.plugin.score, -r.plugin.submitted_at))
    if sort_mode == "Top Rated":
        def bayes(p: MarketplacePlugin) -> float:
            return (14.0 + (p.rating or 0.0) * p.rating_count) / (4.0 + p.rating_count)
        return sorted(rows, key=lambda r: (-bayes(r.plugin), -r.plugin.rating_count, -r.plugin.submitted_at))
    if sort_mode == "Installs":
        return sorted(rows, key=lambda r: (-r.plugin.installs, -r.plugin.score, -r.plugin.submitted_at))
    if sort_mode == "Newest":
        return sorted(
            rows,
            key=lambda r: (-(r.plugin.reviewed_at or r.plugin.submitted_at), -r.plugin.submitted_at),
        )
    return sorted(rows, key=lambda r: (-r.plugin.score, -r.plugin.submitted_at))

"""Domain state, settings persistence, caching, install matching, and error handling."""

from __future__ import annotations

import time
from typing import Any, Callable, Protocol

from .marketplace import AvatarCache, NetworkError, default_plugins_dir, scan_installed_plugins
from .models import (
    BAR_MODES,
    CATEGORIES,
    PAGE_TABS,
    POPUP_TABS,
    SORT_MODES,
    SURFACE_FILTERS,
    SYNC_INTERVAL_CHOICES,
    InstalledPlugin,
    MarketplacePlugin,
    PluginDetail,
    PluginRowView,
    SchemaMismatchError,
    StoreSnapshot,
    build_fenn_install_uri,
    compare_versions,
    parse_catalog_list,
    sort_plugins,
)


SCHEMA_CHANGED_BANNER = "Website plugin handling changed: await update to this plugin"
DEFAULT_VISIBLE_LIMIT = 24
_VALID_SYNC_MINS = frozenset(m for _, m in SYNC_INTERVAL_CHOICES)


class SettingsStore(Protocol):
    """Persistence interface matching `fenn.Plugin.load` and `fenn.Plugin.save`."""

    def load(self, name: str, default: Any = None) -> Any: ...
    def save(self, name: str, value: Any) -> None: ...


class MarketplaceClient(Protocol):
    """Protocol implemented by `ConvexMarketplaceClient` and mock clients in tests."""

    def list_approved(self) -> list[MarketplacePlugin]: ...
    def get_by_slug(self, slug: str) -> PluginDetail: ...


def _serialize_plugin(p: MarketplacePlugin) -> dict[str, Any]:
    return {
        "slug": p.slug,
        "name": p.name,
        "icon": p.icon,
        "version": p.version,
        "description": p.description,
        "details": p.details,
        "runtime": p.runtime,
        "category": p.category,
        "official": p.official,
        "taskbar": p.taskbar,
        "notch": p.notch,
        "featured": p.featured,
        "reviewedAt": p.reviewed_at,
        "submittedAt": p.submitted_at,
        "updatedAt": p.updated_at,
        "repoOwner": p.repo_owner,
        "repoName": p.repo_name,
        "repoUrl": p.repo_url,
        "repoPath": p.repo_path,
        "branch": p.branch,
        "commit": p.commit,
        "stats": {
            "score": p.score,
            "trend": p.trend,
            "installs": p.installs,
            "rating": p.rating,
            "ratingCount": p.rating_count,
        },
        "dev": {
            "name": p.author_name,
            "avatar": p.author_avatar,
            "verified": p.author_verified,
            "handle": p.author_handle,
        },
    }


class StoreController:
    """Coordinates live catalogue refreshes, user preferences, filters, and install state."""

    def __init__(
        self,
        client: MarketplaceClient,
        avatars: AvatarCache,
        store: SettingsStore,
        scanner: Callable[[], dict[str, InstalledPlugin]] = scan_installed_plugins,
        clock: Callable[[], float] = time.time,
        plugins_dir: str | None = None,
    ) -> None:
        self._client = client
        self._avatars = avatars
        self._store = store
        self._scanner = scanner
        self._clock = clock
        self.plugins_dir_path = plugins_dir or str(default_plugins_dir())

        prefs = self._store.load("settings", {}) or {}
        self.active_tab: str = prefs.get("active_tab", "Store")
        if self.active_tab not in PAGE_TABS:
            self.active_tab = "Store"

        self.category: str = prefs.get("category", "All")
        if self.category not in CATEGORIES:
            self.category = "All"

        self.surface: str = prefs.get("surface", "All")
        if self.surface not in SURFACE_FILTERS:
            self.surface = "All"

        self.sort_mode: str = prefs.get("sort_mode", "Popular")
        if self.sort_mode not in SORT_MODES:
            self.sort_mode = "Popular"

        self.check_updates: bool = bool(prefs.get("check_updates", True))
        self.auto_sync: bool = bool(prefs.get("auto_sync", True))
        raw_mins = prefs.get("sync_interval_mins", 10)
        self.sync_interval_mins: int = (
            raw_mins
            if isinstance(raw_mins, int) and not isinstance(raw_mins, bool) and raw_mins in _VALID_SYNC_MINS
            else 10
        )
        self.taskbar_enabled: bool = bool(prefs.get("taskbar_enabled", True))
        self.taskbar_only_on_updates: bool = bool(prefs.get("taskbar_only_on_updates", True))
        self.bar_mode: str = prefs.get("bar_mode", "Updates only")
        if self.bar_mode not in BAR_MODES:
            self.bar_mode = "Updates only"
        self.show_avatars: bool = bool(prefs.get("show_avatars", True))

        self.search_query: str = ""
        self.popup_tab: str = "Store"
        self.show_all: bool = False
        self.selected_slug: str | None = None
        self.host_taskbar_available: bool = True
        self.loading: bool = False
        self.detail_loading: bool = False
        self.error_kind: str | None = None
        self.error_message: str | None = None
        self.status_note: str | None = None

        self._plugins: list[MarketplacePlugin] = []
        self._details: dict[str, PluginDetail] = {}
        self._installed: dict[str, InstalledPlugin] = {}
        self.fetched_at: float | None = None

        self._load_cached_catalog()
        self.refresh_installed()

    def _load_cached_catalog(self) -> None:
        cached = self._store.load("catalog", None)
        if not isinstance(cached, dict):
            return
        raw_items = cached.get("plugins")
        if not isinstance(raw_items, list) or not raw_items:
            return
        try:
            self._plugins = parse_catalog_list(raw_items, now_ms=int(self._clock() * 1000))
            ts = cached.get("fetched_at")
            self.fetched_at = float(ts) if isinstance(ts, (int, float)) else None
        except SchemaMismatchError:
            self._plugins = []
            self.fetched_at = None

    def _save_settings(self) -> None:
        self._store.save(
            "settings",
            {
                "active_tab": self.active_tab,
                "category": self.category,
                "surface": self.surface,
                "sort_mode": self.sort_mode,
                "check_updates": self.check_updates,
                "auto_sync": self.auto_sync,
                "sync_interval_mins": self.sync_interval_mins,
                "taskbar_enabled": self.taskbar_enabled,
                "taskbar_only_on_updates": self.taskbar_only_on_updates,
                "bar_mode": self.bar_mode,
                "show_avatars": self.show_avatars,
            },
        )

    def refresh_installed(self) -> dict[str, InstalledPlugin]:
        """Re-scans local Fenn plugin folders to reflect recent installs or removals."""
        self._installed = self._scanner()
        return self._installed

    def is_stale(self) -> bool:
        """True if no catalogue exists yet or the cache exceeded the configured interval."""
        if not self._plugins or self.fetched_at is None:
            return True
        if self.sync_interval_mins <= 0:
            return False
        return (self._clock() - self.fetched_at) >= (self.sync_interval_mins * 60.0)

    def has_cached_catalog(self) -> bool:
        """True if any live or cached marketplace entries are currently loaded."""
        return len(self._plugins) > 0

    def fetch_catalog_sync(self) -> None:
        """Fetches live catalogue synchronously (used by tests or synchronous scripts)."""
        self.loading = True
        try:
            plugins = self._client.list_approved()
            self._plugins = plugins
            self.fetched_at = self._clock()
            self.error_kind = None
            self.error_message = None
            self.status_note = f"Live from fenn.click · {len(plugins)} plugins"
            self._store.save(
                "catalog",
                {
                    "fetched_at": self.fetched_at,
                    "plugins": [_serialize_plugin(p) for p in plugins],
                },
            )
        except SchemaMismatchError:
            self.error_kind = "schema"
            self.error_message = SCHEMA_CHANGED_BANNER
            self.status_note = SCHEMA_CHANGED_BANNER
        except NetworkError as exc:
            self.error_kind = "network"
            self.error_message = (
                f"Offline ({exc}) · showing cached catalogue"
                if self._plugins
                else f"Could not load catalogue from fenn.click ({exc})"
            )
            self.status_note = self.error_message
        finally:
            self.loading = False

    def fetch_detail_sync(self, slug: str) -> PluginDetail | None:
        """Fetches live detail metadata synchronously (used by tests)."""
        self.detail_loading = True
        try:
            detail = self._client.get_by_slug(slug)
            self._details[slug] = detail
            if self.error_kind == "schema":
                self.error_kind = None
                self.error_message = None
            if self.show_avatars and detail.plugin.author_avatar:
                self._avatars.fetch(detail.plugin.author_avatar)
            return detail
        except SchemaMismatchError:
            self.error_kind = "schema"
            self.error_message = SCHEMA_CHANGED_BANNER
            self.status_note = SCHEMA_CHANGED_BANNER
            return None
        except NetworkError as exc:
            self.error_kind = "network"
            self.error_message = f"Could not load details for '{slug}' ({exc})"
            self.status_note = self.error_message
            return None
        finally:
            self.detail_loading = False

    def apply_catalog_result(self, payload: dict[str, Any]) -> None:
        """Applies a background catalogue fetch result delivered via `app.post(...)`."""
        self.loading = False
        if payload.get("ok"):
            self._plugins = payload["plugins"]
            self.fetched_at = payload["fetched_at"]
            self.error_kind = None
            self.error_message = None
            self.status_note = f"Live from fenn.click · {len(self._plugins)} plugins"
            self._store.save(
                "catalog",
                {
                    "fetched_at": self.fetched_at,
                    "plugins": [_serialize_plugin(p) for p in self._plugins],
                },
            )
            return

        self.error_kind = payload.get("error_kind", "network")
        self.error_message = str(payload.get("error_message") or SCHEMA_CHANGED_BANNER)
        self.status_note = self.error_message

    def apply_detail_result(self, payload: dict[str, Any]) -> None:
        """Applies a background detail fetch result delivered via `app.post(...)`."""
        self.detail_loading = False
        slug = payload.get("slug")
        if payload.get("ok") and slug:
            self._details[slug] = payload["detail"]
            if self.error_kind == "schema":
                self.error_kind = None
                self.error_message = None
            return
        self.error_kind = payload.get("error_kind", "network")
        self.error_message = str(payload.get("error_message") or SCHEMA_CHANGED_BANNER)
        self.status_note = self.error_message

    def get_install_uri(self, slug: str) -> str | None:
        """Returns ready `fenn://install?...` URI if available from detail or catalogue."""
        detail = self._details.get(slug)
        if detail is not None:
            return detail.install_uri
        plugin = next((p for p in self._plugins if p.slug == slug), None)
        if plugin is None:
            return None
        if plugin.official or (plugin.repo_owner and plugin.repo_name and (plugin.commit or plugin.branch)):
            return build_fenn_install_uri(
                slug=plugin.slug,
                official=plugin.official,
                repo_owner=plugin.repo_owner,
                repo_name=plugin.repo_name,
                commit=plugin.commit,
                branch=plugin.branch,
                repo_path=plugin.repo_path,
            )
        return None

    def set_tab(self, tab: str) -> None:
        if tab in PAGE_TABS:
            self.active_tab = tab
            self.selected_slug = None
            self.show_all = False
            self._save_settings()

    def set_popup_tab(self, tab: str) -> None:
        if tab in POPUP_TABS:
            self.popup_tab = tab

    def set_category(self, category: str) -> None:
        if category in CATEGORIES:
            self.category = category
            self.show_all = False
            self._save_settings()

    def set_surface(self, surface: str) -> None:
        if surface in SURFACE_FILTERS:
            self.surface = surface
            self.show_all = False
            self._save_settings()

    def set_sort(self, sort_mode: str) -> None:
        if sort_mode in SORT_MODES:
            self.sort_mode = sort_mode
            self._save_settings()

    def set_search(self, query: str) -> None:
        self.search_query = str(query)

    def clear_filters(self) -> None:
        self.category = "All"
        self.surface = "All"
        self.search_query = ""
        self.show_all = False
        self._save_settings()

    def set_check_updates(self, enabled: bool) -> None:
        self.check_updates = bool(enabled)
        self._save_settings()

    def set_auto_sync(self, enabled: bool) -> None:
        self.auto_sync = bool(enabled)
        self._save_settings()

    def set_sync_interval(self, mins: int) -> None:
        if mins in _VALID_SYNC_MINS:
            self.sync_interval_mins = mins
            self._save_settings()

    def set_taskbar_enabled(self, enabled: bool) -> None:
        self.taskbar_enabled = bool(enabled)
        self._save_settings()

    def set_taskbar_only_on_updates(self, enabled: bool) -> None:
        self.taskbar_only_on_updates = bool(enabled)
        self._save_settings()

    def should_show_taskbar(self, snap: StoreSnapshot, popup_open: bool = False) -> bool:
        """Returns whether the taskbar item should stay visible right now."""
        if not self.host_taskbar_available or not self.taskbar_enabled:
            return False
        if not self.taskbar_only_on_updates:
            return True
        return snap.updates_count > 0 or popup_open

    def set_bar_mode(self, mode: str) -> None:
        if mode in BAR_MODES:
            self.bar_mode = mode
            self._save_settings()

    def set_show_avatars(self, enabled: bool) -> None:
        self.show_avatars = bool(enabled)
        self._save_settings()

    def clear_cache(self) -> None:
        """Clears locally cached catalogue data, detail payloads, and downloaded avatars."""
        self._plugins = []
        self._details.clear()
        self.fetched_at = None
        self.error_kind = None
        self.error_message = None
        self.status_note = "Local cache cleared"
        self._store.save("catalog", None)
        self._avatars.clear()

    def open_detail(self, slug: str) -> None:
        self.selected_slug = slug

    def close_detail(self) -> None:
        self.selected_slug = None
        if self.error_kind == "network":
            self.error_kind = None
            self.error_message = None

    def build_snapshot(self) -> StoreSnapshot:
        """Builds an immutable view snapshot combining live catalogue with local installs."""
        all_rows: list[PluginRowView] = []
        updates_count = 0
        matched_ids: set[str] = set()

        for p in self._plugins:
            local = self._installed.get(p.slug)
            if local is not None:
                matched_ids.add(p.slug)
            has_upd = bool(self.check_updates and local and compare_versions(p.version, local.version))
            if has_upd:
                updates_count += 1
            detail = self._details.get(p.slug)
            uri = detail.install_uri if detail else self.get_install_uri(p.slug)
            avatar_path = self._avatars.get_cached(p.author_avatar) if self.show_avatars else None
            all_rows.append(
                PluginRowView(
                    plugin=p,
                    installed=local,
                    has_update=has_upd,
                    avatar_path=avatar_path,
                    install_uri=uri,
                )
            )

        local_only = sorted(
            (inst for pid, inst in self._installed.items() if pid not in matched_ids),
            key=lambda i: i.name.lower(),
        )

        filtered = all_rows
        if self.active_tab == "Installed":
            filtered = [r for r in filtered if r.installed is not None]
        elif self.active_tab == "Updates":
            filtered = [r for r in filtered if r.has_update]
        else:
            if self.category != "All":
                filtered = [r for r in filtered if r.plugin.category == self.category]
            if self.surface == "Notch":
                filtered = [r for r in filtered if r.plugin.notch]
            elif self.surface == "Taskbar":
                filtered = [r for r in filtered if r.plugin.taskbar]

        q = self.search_query.strip().lower()
        if q:
            filtered = [
                r
                for r in filtered
                if q in r.plugin.name.lower()
                or q in r.plugin.description.lower()
                or q in r.plugin.author_name.lower()
                or q in r.plugin.category.lower()
                or q in r.plugin.runtime.lower()
                or q in r.plugin.details.lower()
            ]
            local_only = [
                inst
                for inst in local_only
                if q in inst.name.lower() or q in inst.plugin_id.lower()
            ]

        sorted_rows = sort_plugins(filtered, self.sort_mode)
        sel_detail = self._details.get(self.selected_slug) if self.selected_slug else None
        sel_installed = self._installed.get(self.selected_slug) if self.selected_slug else None
        sel_plugin = (
            sel_detail.plugin
            if sel_detail is not None
            else next((p for p in self._plugins if p.slug == self.selected_slug), None)
        )
        sel_avatar = (
            self._avatars.get_cached(sel_plugin.author_avatar)
            if (sel_plugin and self.show_avatars)
            else None
        )

        return StoreSnapshot(
            all_plugins=sort_plugins(all_rows, "Popular"),
            visible_plugins=sorted_rows,
            local_only_plugins=local_only,
            total_count=len(all_rows),
            installed_count=len(self._installed),
            updates_count=updates_count,
            active_tab=self.active_tab,
            popup_tab=self.popup_tab,
            category=self.category,
            surface=self.surface,
            sort_mode=self.sort_mode,
            search_query=self.search_query,
            show_all=self.show_all,
            selected_slug=self.selected_slug,
            selected_detail=sel_detail,
            selected_installed=sel_installed,
            selected_avatar_path=sel_avatar,
            loading=self.loading,
            detail_loading=self.detail_loading,
            error_kind=self.error_kind,
            error_message=self.error_message,
            fetched_at=self.fetched_at,
            status_note=self.status_note,
            check_updates=self.check_updates,
            auto_sync=self.auto_sync,
            sync_interval_mins=self.sync_interval_mins,
            taskbar_enabled=self.taskbar_enabled,
            taskbar_only_on_updates=self.taskbar_only_on_updates,
            bar_mode=self.bar_mode,
            show_avatars=self.show_avatars,
            host_taskbar_available=self.host_taskbar_available,
            avatar_cache_count=self._avatars.count(),
            plugins_dir_path=self.plugins_dir_path,
        )

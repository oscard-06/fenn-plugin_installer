"""Entry point for the Plugin Installer Fenn plugin.

Pulls approved marketplace plugins and manifest details live from fenn.click,
matches versions against `%APPDATA%\\Fenn\\plugins`, renders all Notch and
Taskbar surfaces, and launches `fenn://install?...` deep links cleanly.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any

import fenn
from plugin_installer.marketplace import (
    FENN_PLUGINS_URL,
    AvatarCache,
    ConvexMarketplaceClient,
    NetworkError,
    default_plugins_dir,
)
from plugin_installer.models import (
    BAR_MODES,
    CATEGORIES,
    PAGE_TABS,
    POPUP_TABS,
    SORT_MODES,
    SURFACE_FILTERS,
    SYNC_INTERVAL_CHOICES,
    SchemaMismatchError,
)
from plugin_installer.state import SCHEMA_CHANGED_BANNER, StoreController
from plugin_installer.views import (
    build_bar,
    build_bar_menu,
    build_page,
    build_popup,
    build_preview,
    build_tile,
)


PAGE_ACTIONS = [
    {"id": "act:refresh", "icon": "arrow-clockwise", "tooltip": "Sync live catalogue from fenn.click"},
    {"id": "act:open_settings", "icon": "gear", "tooltip": "Open Plugin Installer settings"},
    {"id": "act:open_folder", "icon": "folder-open", "tooltip": "Open installed plugins folder"},
    {"id": "act:open_site", "icon": "arrow-square-out", "tooltip": "Open fenn.click/plugins"},
]

POPUP_ACTIONS = [
    {"id": "act:refresh", "icon": "arrow-clockwise", "tooltip": "Sync live catalogue"},
    {"id": "pop_hdr_settings", "icon": "gear", "tooltip": "Open settings in Notch"},
    {"id": "pop_hdr_store", "icon": "app-window", "tooltip": "Open full store page"},
    {"id": "act:open_site", "icon": "arrow-square-out", "tooltip": "Open fenn.click/plugins"},
]

_SYNC_INTERVAL_BY_LABEL = dict(SYNC_INTERVAL_CHOICES)


def main() -> None:
    app = fenn.Plugin()
    client = ConvexMarketplaceClient()
    avatars = AvatarCache(app.data_dir)
    controller = StoreController(client=client, avatars=avatars, store=app)

    last_sent: dict[str, str] = {}
    layout_dims = {
        "page_w": 608,
        "page_h": 432,
        "popup_w": 416,
        "preview_w": 276,
    }
    catalog_fetching = False
    detail_fetching: set[str] = set()
    pending_installs: set[str] = set()
    avatar_fetching = False

    def _emit_dedup(key: str, payload: dict[str, Any]) -> None:
        encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        if last_sent.get(key) != encoded:
            last_sent[key] = encoded
            fenn.emit(payload)

    def render(
        force_page: bool = False,
        force_popup: bool = False,
        force_preview: bool = False,
    ) -> None:
        controller.host_taskbar_available = bool(app.taskbar)
        snap = controller.build_snapshot()

        tile_view = build_tile(snap, app.tile_size, app.tile_width, app.tile_height)
        _emit_dedup("tile", {"type": "tile", "view": tile_view})

        if app.page_open or force_page:
            page_view = build_page(
                snap,
                inner_width=layout_dims["page_w"],
                inner_height=layout_dims["page_h"],
            )
            _emit_dedup("page", {"type": "page", "view": page_view, "actions": PAGE_ACTIONS})

        if controller.should_show_taskbar(snap, popup_open=app.popup_open):
            app.bar(
                segments=build_bar(snap),
                tooltip=snap.status_note or "Plugin Installer · fenn.click",
                menu=build_bar_menu(snap),
            )
            # Keep preview and popup synced via SDK _once deduplication so clicks never see stale/null views.
            app.preview(build_preview(snap, inner_width=layout_dims["preview_w"]))
            app.popup(
                build_popup(snap, inner_width=layout_dims["popup_w"]),
                title="Plugin Store",
                actions=POPUP_ACTIONS,
            )
        elif app.taskbar:
            app.clear_bar()
            app.clear_preview()
            app.clear_popup()

    def start_catalog_fetch(force: bool = False) -> None:
        nonlocal catalog_fetching
        if catalog_fetching:
            return
        if not force and (not controller.auto_sync or not controller.is_stale()):
            return

        has_cached = controller.has_cached_catalog()
        catalog_fetching = True
        controller.loading = True
        app.badge_pulse()
        render()

        def worker() -> None:
            try:
                plugins = client.list_approved()
                app.post(
                    {
                        "type": "x-catalog-done",
                        "ok": True,
                        "plugins": plugins,
                        "fetched_at": time.time(),
                    }
                )
            except SchemaMismatchError:
                app.post(
                    {
                        "type": "x-catalog-done",
                        "ok": False,
                        "error_kind": "schema",
                        "error_message": SCHEMA_CHANGED_BANNER,
                    }
                )
            except NetworkError as exc:
                app.post(
                    {
                        "type": "x-catalog-done",
                        "ok": False,
                        "error_kind": "network",
                        "error_message": (
                            f"Offline ({exc}) · showing cached catalogue"
                            if has_cached
                            else f"Could not load catalogue from fenn.click ({exc})"
                        ),
                    }
                )
            except Exception as exc:
                app.log(f"Unexpected catalogue sync error: {type(exc).__name__}: {exc}", "error")
                app.post(
                    {
                        "type": "x-catalog-done",
                        "ok": False,
                        "error_kind": "schema",
                        "error_message": SCHEMA_CHANGED_BANNER,
                    }
                )

        threading.Thread(target=worker, daemon=True).start()

    def start_detail_fetch(slug: str, auto_install: bool = False) -> None:
        if auto_install:
            pending_installs.add(slug)
        if slug in detail_fetching:
            return
        detail_fetching.add(slug)
        controller.detail_loading = True
        fetch_avatars = controller.show_avatars
        render()

        def worker() -> None:
            try:
                detail = client.get_by_slug(slug)
                if fetch_avatars and detail.plugin.author_avatar:
                    avatars.fetch(detail.plugin.author_avatar)
                app.post(
                    {
                        "type": "x-detail-done",
                        "ok": True,
                        "slug": slug,
                        "detail": detail,
                    }
                )
            except SchemaMismatchError:
                app.post(
                    {
                        "type": "x-detail-done",
                        "ok": False,
                        "slug": slug,
                        "error_kind": "schema",
                        "error_message": SCHEMA_CHANGED_BANNER,
                    }
                )
            except NetworkError as exc:
                app.post(
                    {
                        "type": "x-detail-done",
                        "ok": False,
                        "slug": slug,
                        "error_kind": "network",
                        "error_message": f"Could not load details for '{slug}' ({exc})",
                    }
                )
            except Exception as exc:
                app.log(f"Unexpected detail sync error: {type(exc).__name__}: {exc}", "error")
                app.post(
                    {
                        "type": "x-detail-done",
                        "ok": False,
                        "slug": slug,
                        "error_kind": "schema",
                        "error_message": SCHEMA_CHANGED_BANNER,
                    }
                )

        threading.Thread(target=worker, daemon=True).start()

    def start_avatar_prefetch() -> None:
        nonlocal avatar_fetching
        if avatar_fetching or not controller.show_avatars:
            return
        snap = controller.build_snapshot()
        urls: list[str] = []
        seen: set[str] = set()
        for row in snap.visible_plugins[:24]:
            url = row.plugin.author_avatar
            if url and url not in seen and avatars.get_cached(url) is None:
                seen.add(url)
                urls.append(url)
        if not urls:
            return
        avatar_fetching = True

        def worker() -> None:
            changed = False
            for url in urls[:16]:
                if avatars.fetch(url) is not None:
                    changed = True
            app.post({"type": "x-avatar-done", "changed": changed})

        threading.Thread(target=worker, daemon=True).start()

    def schedule_post_install_rescans() -> None:
        for delay in (3.0, 8.0, 15.0):
            timer = threading.Timer(delay, lambda: app.post({"type": "x-rescan-installed"}))
            timer.daemon = True
            timer.start()

    def trigger_install(slug: str) -> None:
        uri = controller.get_install_uri(slug)
        if uri:
            controller.status_note = f"Launching Fenn installer for '{slug}'…"
            app.log(f"Opening install deep link: {uri}")
            app.open(uri)
            schedule_post_install_rescans()
            render()
            return
        start_detail_fetch(slug, auto_install=True)

    @app.on_message("hello")
    def on_hello(msg: dict[str, Any]) -> None:
        del msg
        controller.refresh_installed()
        render(force_page=True, force_popup=True, force_preview=True)
        # Always populate the initial live catalogue once if empty, else follow user settings.
        start_catalog_fetch(force=not controller.has_cached_catalog())

    @app.on_message("layout")
    def on_layout(msg: dict[str, Any]) -> None:
        target = msg.get("target")
        width = msg.get("width")
        height = msg.get("height")
        if target == "page" and isinstance(width, (int, float)) and width > 0:
            layout_dims["page_w"] = int(width)
            if isinstance(height, (int, float)) and height > 0:
                layout_dims["page_h"] = int(height)
            render(force_page=True)
            return
        if target == "popup" and isinstance(width, (int, float)) and width > 0:
            layout_dims["popup_w"] = int(width)
            render(force_popup=True)
            return
        if target == "preview" and isinstance(width, (int, float)) and width > 0:
            layout_dims["preview_w"] = int(width)
            render(force_preview=True)
            return
        render()

    @app.on_message("theme")
    def on_theme(msg: dict[str, Any]) -> None:
        del msg
        render()

    @app.on_message("taskbar")
    def on_taskbar(msg: dict[str, Any]) -> None:
        del msg
        render(force_popup=True, force_preview=True)

    @app.on_message("hotkey")
    def on_hotkey(msg: dict[str, Any]) -> None:
        del msg
        controller.refresh_installed()
        if controller.auto_sync and (controller.is_stale() or controller.error_kind is not None):
            start_catalog_fetch(force=True)
        app.show()
        render(force_page=True)

    @app.on_message("page_open")
    def on_page_open(msg: dict[str, Any]) -> None:
        del msg
        controller.refresh_installed()
        if (controller.auto_sync and controller.is_stale()) or not controller.has_cached_catalog():
            start_catalog_fetch(force=True)
        else:
            start_avatar_prefetch()
        render(force_page=True)

    @app.on_message("popup_open")
    def on_popup_open(msg: dict[str, Any]) -> None:
        del msg
        controller.refresh_installed()
        if (controller.auto_sync and controller.is_stale()) or not controller.has_cached_catalog():
            start_catalog_fetch(force=True)
        render(force_popup=True)

    @app.on_message("popup_close")
    def on_popup_close(msg: dict[str, Any]) -> None:
        del msg
        render()

    @app.on_message("preview_open")
    def on_preview_open(msg: dict[str, Any]) -> None:
        del msg
        render(force_preview=True)

    @app.on_message("x-catalog-done")
    def on_catalog_done(msg: dict[str, Any]) -> None:
        nonlocal catalog_fetching
        catalog_fetching = False
        app.clear_badge()
        controller.apply_catalog_result(msg)
        if msg.get("ok"):
            start_avatar_prefetch()
        elif msg.get("error_kind") == "schema":
            app.log(SCHEMA_CHANGED_BANNER, "error")
        render()

    @app.on_message("x-detail-done")
    def on_detail_done(msg: dict[str, Any]) -> None:
        slug = msg.get("slug") or ""
        detail_fetching.discard(slug)
        controller.apply_detail_result(msg)
        if msg.get("ok") and slug in pending_installs:
            pending_installs.discard(slug)
            uri = controller.get_install_uri(slug)
            if uri:
                controller.status_note = f"Launching Fenn installer for '{slug}'…"
                app.open(uri)
                schedule_post_install_rescans()
        else:
            pending_installs.discard(slug)
        render()

    @app.on_message("x-avatar-done")
    def on_avatar_done(msg: dict[str, Any]) -> None:
        nonlocal avatar_fetching
        avatar_fetching = False
        if msg.get("changed"):
            render()

    @app.on_message("x-rescan-installed")
    def on_rescan_installed(msg: dict[str, Any]) -> None:
        del msg
        controller.refresh_installed()
        render()

    @app.on_message("shutdown")
    def on_shutdown(msg: dict[str, Any]) -> None:
        del msg
        controller.set_tab(controller.active_tab)

    @app.on_message("event")
    def on_event(msg: dict[str, Any]) -> None:
        eid = msg.get("id") or ""
        val = msg.get("value")

        if eid in ("act:refresh", "sett:sync_now", "retry_fetch", "page_retry", "pop_retry"):
            controller.refresh_installed()
            start_catalog_fetch(force=True)
            render()
            return

        if eid in ("act:open_site", "open_site", "page_site", "pop_site"):
            app.open(FENN_PLUGINS_URL)
            return

        if eid == "act:open_folder":
            target = default_plugins_dir()
            target.mkdir(parents=True, exist_ok=True)
            app.open(str(target))
            return

        if eid in ("act:open_settings", "go_settings", "pop_hdr_settings", "pop_footer_settings"):
            if eid == "act:open_settings" and controller.active_tab == "Settings" and app.page_open:
                controller.set_tab("Store")
            else:
                controller.set_tab("Settings")
            if app.popup_open:
                app.close_popup()
            app.show()
            render(force_page=True)
            return

        if eid in ("pop_hdr_store", "pop_footer_store", "menu:open_page"):
            controller.close_detail()
            if controller.active_tab == "Settings":
                controller.set_tab("Store")
            if app.popup_open:
                app.close_popup()
            app.show()
            render(force_page=True)
            return

        if eid in ("menu:open_installed", "menu:open_updates"):
            target_tab = "Installed" if eid == "menu:open_installed" else "Updates"
            controller.set_tab(target_tab)
            controller.refresh_installed()
            if app.popup_open:
                app.close_popup()
            app.show()
            render(force_page=True)
            return

        if eid == "menu:toggle_updates":
            controller.set_check_updates(not controller.check_updates)
            render()
            return

        if eid == "sett:taskbar_enabled":
            controller.set_taskbar_enabled(bool(val))
            render()
            return

        if eid == "sett:taskbar_only_on_updates":
            controller.set_taskbar_only_on_updates(bool(val))
            render()
            return

        if eid == "sett:check_updates":
            controller.set_check_updates(bool(val))
            render()
            return

        if eid in ("sett:enable_updates", "pop_enable_updates"):
            controller.set_check_updates(True)
            controller.refresh_installed()
            render()
            return

        if eid == "sett:auto_sync":
            controller.set_auto_sync(bool(val))
            render()
            return

        if eid == "sett:show_avatars":
            controller.set_show_avatars(bool(val))
            if controller.show_avatars:
                start_avatar_prefetch()
            render()
            return

        if eid == "sett:bar_mode" and isinstance(val, dict):
            label = val.get("label")
            if isinstance(label, str) and label in BAR_MODES:
                controller.set_bar_mode(label)
                render()
            return

        if eid == "sett:sync_interval" and isinstance(val, dict):
            label = val.get("label")
            if isinstance(label, str) and label in _SYNC_INTERVAL_BY_LABEL:
                controller.set_sync_interval(_SYNC_INTERVAL_BY_LABEL[label])
                render()
            return

        if eid == "sett:clear_cache":
            controller.clear_cache()
            render(force_page=True)
            return

        if eid == "page_tab" and isinstance(val, dict):
            label = val.get("label")
            if isinstance(label, str) and label in PAGE_TABS:
                controller.set_tab(label)
                if label in ("Installed", "Updates"):
                    controller.refresh_installed()
                if label != "Settings" and (
                    (controller.auto_sync and controller.is_stale())
                    or not controller.has_cached_catalog()
                ):
                    start_catalog_fetch(force=True)
                render(force_page=True)
            return

        if eid in ("search_query", "pop_search"):
            controller.set_search("" if val is None else str(val))
            render()
            return

        if eid == "cat_chips" and isinstance(val, dict):
            label = val.get("label")
            if isinstance(label, str) and label in CATEGORIES:
                controller.set_category(label)
                render()
            return

        if eid == "surf_chips" and isinstance(val, dict):
            label = val.get("label")
            if isinstance(label, str) and label in SURFACE_FILTERS:
                controller.set_surface(label)
                render()
            return

        if eid == "sort_chips" and isinstance(val, dict):
            label = val.get("label")
            if isinstance(label, str) and label in SORT_MODES:
                controller.set_sort(label)
                render()
            return

        if eid == "pop_filter" and isinstance(val, dict):
            label = val.get("label")
            if isinstance(label, str) and label in POPUP_TABS:
                controller.set_popup_tab(label)
                render(force_popup=True)
            return

        if eid == "filter_updates":
            controller.set_tab("Updates")
            controller.refresh_installed()
            render(force_page=True)
            return

        if eid in ("clear_filters", "clear_empty", "pop_clear"):
            controller.clear_filters()
            controller.set_popup_tab("Store")
            render()
            return

        if eid == "show_all_btn":
            controller.show_all = True
            render()
            return

        if eid == "back_catalog":
            controller.close_detail()
            render(force_page=True)
            return

        if eid.startswith("install:"):
            trigger_install(eid.split(":", 1)[1])
            return

        if eid.startswith("pop_install:"):
            trigger_install(eid.split(":", 1)[1])
            return

        if eid.startswith("detail:") or eid.startswith("more_detail:"):
            slug = eid.split(":", 1)[1]
            controller.open_detail(slug)
            start_detail_fetch(slug)
            render(force_page=True)
            return

        if eid.startswith("pop_detail:"):
            slug = eid.split(":", 1)[1]
            if controller.active_tab == "Settings":
                controller.set_tab("Store")
            controller.open_detail(slug)
            if app.popup_open:
                app.close_popup()
            app.show()
            start_detail_fetch(slug)
            render(force_page=True)
            return

        if eid.startswith("open_web:"):
            slug = eid.split(":", 1)[1]
            app.open(f"{FENN_PLUGINS_URL}/{slug}")
            return

        if eid.startswith("open_github:"):
            slug = eid.split(":", 1)[1]
            row = next((r for r in controller.build_snapshot().all_plugins if r.plugin.slug == slug), None)
            if row and row.plugin.repo_url:
                app.open(row.plugin.repo_url)
            return

    app.run()


if __name__ == "__main__":
    main()

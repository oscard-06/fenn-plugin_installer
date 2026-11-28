"""Responsive Fenn UI builders for Notch tiles, Notch page, Taskbar pill, preview, and popup.

Every row/column adheres to Fenn's renderer constraints:
- Never place fill-width inputs or wrapped text inside `row(..., align="center")`.
- Place at most one fixed node after `fenn.spacer()` in any `row`.
- Keep one top-level `scroll=True` column for interactive pages and popups.
- Avoid missing-glyph symbols such as checkmarks; use Phosphor icons instead.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import fenn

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
    PluginRowView,
    StoreSnapshot,
)
from .state import DEFAULT_VISIBLE_LIMIT, SCHEMA_CHANGED_BANNER


def _truncate(text: str, limit: int) -> str:
    clean = " ".join((text or "").split())
    if len(clean) <= limit:
        return clean
    return clean[: max(1, limit - 1)].rstrip() + "…"


def _format_count(value: int) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 10_000:
        return f"{value // 1000}k"
    if value >= 1_000:
        return f"{value / 1_000:.1f}k"
    return str(value)


def _format_time_ago(ts: float | None) -> str:
    if ts is None:
        return "Never synced"
    delta = max(0, int(datetime.now().timestamp() - ts))
    if delta < 45:
        return "Synced just now"
    if delta < 3600:
        return f"Synced {delta // 60}m ago"
    if delta < 86400:
        return f"Synced {delta // 3600}h ago"
    return f"Synced {delta // 86400}d ago"


def _format_time_short(ts: float | None) -> str:
    if ts is None:
        return "unsynced"
    delta = max(0, int(datetime.now().timestamp() - ts))
    if delta < 45:
        return "now"
    if delta < 3600:
        return f"{delta // 60}m"
    if delta < 86400:
        return f"{delta // 3600}h"
    return f"{delta // 86400}d"


def _format_date_ms(ts_ms: int | None) -> str:
    if not ts_ms:
        return "Unknown"
    return datetime.fromtimestamp(ts_ms / 1000.0).strftime("%Y-%m-%d")


def _surface_label(plugin: MarketplacePlugin) -> str:
    if plugin.notch and plugin.taskbar:
        return "Notch + Taskbar"
    if plugin.taskbar:
        return "Taskbar"
    return "Notch"


def _large_tile_tag(st_label: str) -> str:
    return {
        "Update": "Upd",
        "Installed": "Inst",
        "Updated": "Upd",
    }.get(st_label, _truncate(st_label, 5))


def _row_status(row: PluginRowView) -> tuple[str, str]:
    """Returns `(short_status, colour_token)` reflecting install or badge state."""
    if row.has_update:
        return "Update", "green"
    if row.installed is not None:
        return "Installed", "teal"
    if row.plugin.badge_label == "Pick":
        return "Pick", "accent"
    if row.plugin.badge_label == "New":
        return "New", "blue"
    if row.plugin.badge_label == "Updated":
        return "Updated", "yellow"
    return _format_count(row.plugin.installs), "dim"


def _install_cta(row: PluginRowView) -> tuple[str, str, bool]:
    """Returns `(button_label, icon_name, primary)` for install buttons."""
    if row.has_update:
        return _truncate(f"Update v{row.plugin.version}", 16), "download", True
    if row.installed is not None:
        return _truncate(f"Installed v{row.installed.version}", 18), "check-circle", False
    return "Install", "download-simple", True


def _row_rating_text(plugin: MarketplacePlugin) -> str:
    if plugin.rating is not None and plugin.rating_count > 0:
        return f"★ {plugin.rating:.1f} ({plugin.rating_count})"
    return "Unrated"


def _spotlight_rows(snap: StoreSnapshot, limit: int = 5) -> list[PluginRowView]:
    return sorted(
        snap.all_plugins,
        key=lambda r: (not r.has_update, -r.plugin.trend, -r.plugin.score),
    )[:limit]


# ---------------------------------------------------------------------------
# Notch Tiles (no BIG_CONTROLS, no nested column-inside-row with spacer)
# ---------------------------------------------------------------------------


def build_tile(
    snap: StoreSnapshot,
    tile_size: str | None = None,
    width: int | None = None,
    height: int | None = None,
) -> dict[str, Any]:
    """Builds responsive Notch tile adapting cleanly when the user resizes tiles."""
    del height
    size = tile_size or "wide"
    w = int(width or {"small": 44, "wide": 104, "large": 104}.get(size, 104))
    name_limit = max(9, (w - 46) // 6)
    wide_sub_limit = max(16, (w - 12) // 5)

    if snap.error_kind == "schema":
        if size == "small":
            return fenn.column(
                [
                    fenn.icon("warning", size=18, color="red", tooltip=SCHEMA_CHANGED_BANNER),
                    fenn.text("Site!", size="small", color="red", bold=True),
                ],
                gap=2,
                align="center",
                justify="center",
                tooltip=SCHEMA_CHANGED_BANNER,
            )
        if size == "wide":
            return fenn.column(
                [
                    fenn.row(
                        [
                            fenn.icon("warning", size=14, color="red"),
                            fenn.text("Store", size="small", bold=True),
                            fenn.spacer(),
                            fenn.text("Paused", size="small", color="red", bold=True),
                        ],
                        gap=4,
                        align="center",
                    ),
                    fenn.text("Site handling changed", size="small", color="red"),
                ],
                gap=2,
                justify="center",
                tooltip=SCHEMA_CHANGED_BANNER,
            )
        return fenn.column(
            [
                fenn.row(
                    [
                        fenn.icon("warning", size=15, color="red"),
                        fenn.text("Plugin Store", size="small", bold=True),
                        fenn.spacer(),
                        fenn.text("Alert", size="small", color="red", bold=True),
                    ],
                    gap=4,
                    align="center",
                ),
                fenn.divider(),
                fenn.text(SCHEMA_CHANGED_BANNER, size="small", color="red", wrap=True),
                fenn.spacer(),
                fenn.text("Click to open recovery", size="small", color="dim"),
            ],
            gap=4,
            tooltip=SCHEMA_CHANGED_BANNER,
        )

    count_text = str(snap.updates_count) if snap.updates_count > 0 else str(snap.total_count)
    main_color = "green" if snap.updates_count > 0 else "accent"
    if snap.error_kind == "network" and snap.total_count == 0:
        count_text = "--"
        main_color = "orange"

    if size == "small":
        return fenn.column(
            [
                fenn.icon("storefront", size=18, color=main_color),
                fenn.text(
                    "..." if (snap.loading and snap.total_count == 0) else count_text,
                    size="small",
                    color="green" if snap.updates_count > 0 else "text",
                    bold=True,
                ),
            ],
            gap=2,
            align="center",
            justify="center",
            tooltip=snap.status_note or "Open Plugin Installer",
        )

    if size == "wide":
        right_label = (
            f"{snap.updates_count} upd"
            if snap.updates_count > 0
            else (f"{snap.total_count} live" if snap.total_count > 0 else "Syncing")
        )
        right_color = "green" if snap.updates_count > 0 else ("dim" if snap.total_count > 0 else "accent")
        sub_label = (
            "Offline cache"
            if snap.error_kind == "network" and snap.total_count > 0
            else (
                "Offline"
                if snap.error_kind == "network"
                else (
                    f"{snap.installed_count} installed"
                    if snap.check_updates
                    else f"{snap.installed_count} inst · quiet"
                )
            )
        )
        return fenn.column(
            [
                fenn.row(
                    [
                        fenn.icon("storefront", size=14, color=main_color),
                        fenn.text("Store", size="small", bold=True),
                        fenn.spacer(),
                        fenn.text(right_label, size="small", color=right_color, bold=True),
                    ],
                    gap=4,
                    align="center",
                ),
                fenn.text(_truncate(sub_label, wide_sub_limit), size="small", color="dim"),
            ],
            gap=2,
            justify="center",
            tooltip=snap.status_note or "Open Plugin Installer",
        )

    children: list[dict[str, Any]] = [
        fenn.row(
            [
                fenn.icon("storefront", size=14, color=main_color),
                fenn.text("Store", size="small", bold=True),
                fenn.spacer(),
                fenn.text(
                    f"{snap.total_count}" if snap.total_count > 0 else "--",
                    size="small",
                    color="accent",
                    bold=True,
                ),
            ],
            gap=4,
            align="center",
        ),
        fenn.divider(),
    ]

    if snap.loading and not snap.all_plugins:
        children.append(fenn.text("Syncing fenn.click…", size="small", color="dim", wrap=True))
    elif snap.error_kind == "network" and not snap.all_plugins:
        children.append(fenn.text("Offline · click to retry", size="small", color="orange", wrap=True))
    else:
        for row in _spotlight_rows(snap, limit=2):
            st_label, st_col = _row_status(row)
            children.append(
                fenn.row(
                    [
                        fenn.icon(row.plugin.icon, size=12, color="green" if row.has_update else "accent"),
                        fenn.text(_truncate(row.plugin.name, name_limit), size="small", bold=True),
                        fenn.spacer(),
                        fenn.text(_large_tile_tag(st_label), size="small", color=st_col),
                    ],
                    gap=4,
                    align="center",
                )
            )
        footer_text = (
            f"{snap.updates_count} update{'s' if snap.updates_count != 1 else ''}"
            if snap.updates_count > 0
            else f"{snap.installed_count} local"
        )
        children.extend(
            [
                fenn.spacer(),
                fenn.text(footer_text, size="small", color="green" if snap.updates_count > 0 else "dim"),
            ]
        )

    return fenn.column(children, gap=3, tooltip=snap.status_note or "Open Plugin Installer")


# ---------------------------------------------------------------------------
# Taskbar Pill, Context Menu, Hover Preview, and Popup
# ---------------------------------------------------------------------------


def build_bar(snap: StoreSnapshot) -> list[dict[str, Any]]:
    """Builds compact taskbar pill segment (`<= 14` chars per text and sub)."""
    if snap.error_kind == "schema":
        return [
            fenn.segment(
                text="Site Changed",
                icon="warning",
                badge="!",
                sub="Update store",
                color="red",
            )
        ]

    if snap.loading and snap.total_count == 0:
        return [fenn.segment(text="Syncing…", icon="storefront", sub="fenn.click", color="accent")]

    if snap.error_kind == "network" and snap.total_count == 0:
        return [fenn.segment(text="Offline", icon="warning-circle", sub="Store", color="orange")]

    if snap.bar_mode == "Minimal":
        if snap.updates_count > 0:
            return [fenn.segment(text=f"{snap.updates_count} upd", icon="storefront", color="green")]
        return [fenn.segment(text=str(snap.total_count), icon="storefront", color="accent")]

    if snap.bar_mode == "Updates only":
        if not snap.check_updates:
            return [fenn.segment(text="Upd Off", icon="storefront", sub="Manual", color="dim")]
        if snap.updates_count > 0:
            label = f"{snap.updates_count} update" if snap.updates_count == 1 else f"{snap.updates_count} updates"
            return [fenn.segment(text=label[:14], icon="storefront", badge="!", sub="Ready", color="green")]
        return [fenn.segment(text="Up to date", icon="storefront", sub=f"{snap.installed_count} local"[:14], color="teal")]

    if snap.updates_count > 0:
        label = f"{snap.updates_count} update" if snap.updates_count == 1 else f"{snap.updates_count} updates"
        sub = f"{snap.total_count} live" if snap.total_count > 0 else "Store"
        return [
            fenn.segment(
                text=label[:14],
                icon="storefront",
                badge="!",
                sub=sub[:14],
                color="green",
            )
        ]

    return [
        fenn.segment(
            text=f"{snap.total_count} live"[:14],
            icon="storefront",
            sub=f"{snap.installed_count} local"[:14],
            color="accent",
        )
    ]


def build_bar_menu(snap: StoreSnapshot) -> list[dict[str, Any]]:
    """Builds the taskbar right-click context menu aligned with Notch tabs and settings."""
    return [
        fenn.menu_item("menu:open_page", "Open Plugin Store", icon="storefront"),
        fenn.menu_item("menu:open_installed", "Installed Plugins", icon="package"),
        fenn.menu_item(
            "menu:open_updates",
            f"Pending Updates ({snap.updates_count})" if snap.updates_count > 0 else "Check Updates",
            icon="download",
        ),
        fenn.menu_item("act:open_settings", "Open Settings", icon="gear"),
        fenn.menu_item("act:refresh", "Sync from fenn.click", icon="arrow-clockwise"),
        fenn.menu_item(
            "menu:toggle_updates",
            "Disable Update Checks" if snap.check_updates else "Enable Update Checks",
            icon="check-circle",
        ),
        fenn.menu_item("act:open_folder", "Open Plugins Folder", icon="folder-open"),
        fenn.menu_item("act:open_site", "Open fenn.click/plugins", icon="arrow-square-out"),
    ]


def build_preview(snap: StoreSnapshot, inner_width: int = 276) -> dict[str, Any]:
    """Builds the taskbar hover preview card with flat aligned rows."""
    name_limit = max(16, (int(inner_width) - 108) // 6)
    if snap.error_kind == "schema":
        return fenn.column(
            [
                fenn.row(
                    [
                        fenn.icon("warning", size=16, color="red"),
                        fenn.text("Plugin Installer", bold=True),
                        fenn.spacer(),
                        fenn.text("Schema Drift", size="small", color="red", bold=True),
                    ],
                    gap=6,
                    align="center",
                ),
                fenn.divider(),
                fenn.text(SCHEMA_CHANGED_BANNER, size="body", color="red", bold=True, wrap=True),
                fenn.text(
                    "Click the taskbar pill to open fenn.click/plugins or retry.",
                    size="small",
                    color="dim",
                    wrap=True,
                ),
            ],
            gap=6,
        )

    sync_tag = (
        "Syncing…"
        if snap.loading
        else ("Offline cache" if snap.error_kind == "network" else "Live")
    )
    sync_color = (
        "accent" if snap.loading else ("orange" if snap.error_kind == "network" else "green")
    )

    update_note = (
        f"{snap.updates_count} updates"
        if snap.check_updates
        else "update checks off"
    )
    children: list[dict[str, Any]] = [
        fenn.row(
            [
                fenn.icon("storefront", size=16, color="accent"),
                fenn.text("Plugin Store", bold=True),
                fenn.spacer(),
                fenn.text(sync_tag, size="small", color=sync_color, bold=True),
            ],
            gap=6,
            align="center",
        ),
        fenn.text(
            f"{snap.total_count} approved · {snap.installed_count} installed · {update_note}",
            size="small",
            color="dim",
        ),
        fenn.divider(),
    ]

    if snap.error_kind == "network" and not snap.all_plugins:
        children.append(
            fenn.text(
                snap.error_message or "Offline · click pill to retry",
                size="small",
                color="orange",
                wrap=True,
            )
        )
        return fenn.column(children, gap=5)

    spotlight = _spotlight_rows(snap, limit=5)
    for row in spotlight:
        st_label, st_col = _row_status(row)
        children.append(
            fenn.row(
                [
                    fenn.icon(row.plugin.icon, size=14, color="green" if row.has_update else "accent"),
                    fenn.text(_truncate(row.plugin.name, name_limit), size="small", bold=True),
                    fenn.spacer(),
                    fenn.text(st_label, size="small", color=st_col),
                ],
                gap=6,
                align="center",
            )
        )

    if not spotlight:
        children.append(fenn.text("Loading catalogue from fenn.click…", size="small", color="dim"))

    return fenn.column(children, gap=5)


def _schema_error_card(id_prefix: str) -> dict[str, Any]:
    """Prominent error card shown when the fenn.click API or schema changes."""
    return fenn.card(
        [
            fenn.row(
                [
                    fenn.icon("warning", size=20, color="red"),
                    fenn.text("Marketplace Schema Changed", size="title", color="red", bold=True),
                ],
                gap=8,
                align="center",
            ),
            fenn.text(SCHEMA_CHANGED_BANNER, size="body", color="red", bold=True, wrap=True),
            fenn.text(
                "The live API or plugin payload returned by fenn.click differs from what this version expects.",
                size="small",
                color="dim",
                wrap=True,
            ),
            fenn.row(
                [
                    fenn.button(f"{id_prefix}retry", label="Retry Sync", icon="arrow-clockwise"),
                    fenn.spacer(),
                    fenn.button(
                        f"{id_prefix}site",
                        label="Open fenn.click/plugins",
                        icon="arrow-square-out",
                        primary=True,
                    ),
                ],
                gap=8,
                align="center",
            ),
        ],
        padding=12,
        gap=8,
    )


def build_popup(snap: StoreSnapshot, inner_width: int = 416) -> dict[str, Any]:
    """Builds the scrollable taskbar quick-browse and 1-click install popup."""
    if snap.error_kind == "schema":
        return fenn.column([_schema_error_card("pop_")], gap=10, scroll=True, id="popup_scroll")

    if snap.error_kind == "network" and not snap.all_plugins:
        return fenn.column(
            [
                fenn.card(
                    [
                        fenn.row(
                            [
                                fenn.icon("warning-circle", size=20, color="orange"),
                                fenn.text("Could not reach fenn.click", bold=True, color="orange"),
                            ],
                            gap=8,
                            align="center",
                        ),
                        fenn.text(
                            snap.error_message or "Check your internet connection and try again.",
                            size="small",
                            color="dim",
                            wrap=True,
                        ),
                        fenn.row(
                            [
                                fenn.button("pop_retry", label="Retry", icon="arrow-clockwise", primary=True),
                                fenn.spacer(),
                                fenn.button("pop_site", label="fenn.click/plugins", icon="arrow-square-out"),
                            ],
                            gap=8,
                            align="center",
                        ),
                    ],
                    padding=12,
                    gap=8,
                )
            ],
            gap=8,
            scroll=True,
            id="popup_scroll",
        )

    tab_idx = POPUP_TABS.index(snap.popup_tab) if snap.popup_tab in POPUP_TABS else 0
    content_w = max(240, int(inner_width) - 20)

    header: list[dict[str, Any]] = [
        fenn.text_input(
            "pop_search",
            value=snap.search_query,
            hint="Search live plugins…",
            width=content_w,
            live=True,
        ),
        fenn.chips("pop_filter", list(POPUP_TABS), selected=tab_idx),
    ]

    if snap.error_kind == "network":
        header.append(
            fenn.text(
                f"Offline · showing cached catalogue ({_format_time_ago(snap.fetched_at)})",
                size="small",
                color="orange",
                wrap=True,
            )
        )

    source_rows = list(snap.all_plugins)
    if snap.popup_tab == "Installed":
        source_rows = [r for r in source_rows if r.installed is not None]
    elif snap.popup_tab == "Updates":
        source_rows = [r for r in source_rows if r.has_update]
    elif snap.popup_tab == "Trending":
        source_rows = sorted(source_rows, key=lambda r: (-r.plugin.trend, -r.plugin.score))

    q = snap.search_query.strip().lower()
    if q:
        source_rows = [
            r
            for r in source_rows
            if q in r.plugin.name.lower()
            or q in r.plugin.description.lower()
            or q in r.plugin.author_name.lower()
            or q in r.plugin.category.lower()
        ]

    list_body: list[dict[str, Any]] = []
    quick_rows = source_rows[:8]
    for row in quick_rows:
        p = row.plugin
        st_label, st_col = _row_status(row)
        btn_label, btn_icon, primary = _install_cta(row)
        short_btn = "Update" if row.has_update else ("Installed" if row.installed else "Install")
        list_body.append(
            fenn.card(
                [
                    fenn.row(
                        [
                            fenn.icon(p.icon, size=18, color="green" if row.has_update else "accent"),
                            fenn.column(
                                [
                                    fenn.text(_truncate(f"{p.name} v{p.version}", 28), bold=True),
                                    fenn.text(
                                        _truncate(f"{p.author_name} · {_row_rating_text(p)}", 34),
                                        size="small",
                                        color="dim",
                                    ),
                                ],
                                gap=1,
                            ),
                            fenn.spacer(),
                            fenn.button(
                                f"pop_install:{p.slug}",
                                label=short_btn,
                                icon=btn_icon,
                                primary=primary,
                                tooltip=f"{btn_label} via Fenn",
                            ),
                        ],
                        gap=8,
                        align="center",
                    ),
                    fenn.text(_truncate(p.description, 72), size="small", color="dim", wrap=True),
                    fenn.row(
                        [
                            fenn.text(
                                f"{st_label} · {_surface_label(p)}",
                                size="small",
                                color=st_col if row.has_update or row.installed else "faint",
                            ),
                            fenn.spacer(),
                            fenn.button(
                                f"pop_detail:{p.slug}",
                                label="Details",
                                icon="magnifying-glass",
                                tooltip=f"Inspect {p.name}",
                            ),
                        ],
                        gap=8,
                        align="center",
                    ),
                ],
                padding=8,
                gap=4,
            )
        )

    if not quick_rows:
        if snap.popup_tab == "Updates" and not snap.check_updates:
            empty_msg = "Update checks are currently disabled in Settings."
            empty_btn = fenn.button("pop_enable_updates", label="Enable Update Checks", icon="download", primary=True)
        elif snap.popup_tab == "Updates":
            empty_msg = "All installed marketplace plugins match the latest live release."
            empty_btn = fenn.button("pop_retry", label="Check Now", icon="arrow-clockwise")
        else:
            empty_msg = (
                "No live plugins loaded yet."
                if snap.loading
                else "No plugins matched this filter."
            )
            empty_btn = fenn.button("pop_clear", label="Show Store", icon="storefront")

        list_body.append(
            fenn.card(
                [
                    fenn.text(empty_msg, size="body", color="dim", wrap=True),
                    empty_btn,
                ],
                padding=10,
                gap=6,
            )
        )

    more_label = (
        f"All {len(source_rows)} Plugins"
        if len(source_rows) > len(quick_rows)
        else "Open Full Store"
    )
    list_body.append(
        fenn.row(
            [
                fenn.button("pop_footer_settings", label="Settings", icon="gear"),
                fenn.spacer(),
                fenn.button("pop_footer_store", label=more_label, icon="app-window"),
            ],
            gap=8,
            align="center",
        )
    )

    return fenn.column(
        header + [fenn.column(list_body, gap=6, scroll=True, id="popup_list_scroll")],
        gap=8,
    )


# ---------------------------------------------------------------------------
# Notch Page (640x480 Store, Installed, Updates, Settings, and Detail Views)
# ---------------------------------------------------------------------------


def _build_browse_card(row: PluginRowView) -> dict[str, Any]:
    p = row.plugin
    st_label, st_col = _row_status(row)
    btn_label, btn_icon, primary = _install_cta(row)

    title_line = f"{p.name} v{p.version}"
    author_line = f"by {p.author_name}"
    if row.has_update and row.installed:
        author_line = f"{author_line} · Installed v{row.installed.version}"
    elif row.installed:
        author_line = f"{author_line} · Installed"
    elif p.badge_label:
        author_line = f"{author_line} · {p.badge_label}"

    if row.avatar_path:
        trailing: dict[str, Any] = fenn.image(
            path=row.avatar_path,
            width=22,
            height=22,
            rounding=11,
            tooltip=p.author_name,
        )
    elif p.author_verified:
        trailing = fenn.icon("seal-check", size=16, color="teal", tooltip="Verified creator")
    else:
        trailing = fenn.text(st_label, size="small", color=st_col, bold=bool(row.has_update))

    meta = (
        f"{_row_rating_text(p)}  ·  {_format_count(p.installs)} installs  ·  "
        f"{p.runtime}  ·  {_surface_label(p)}"
    )

    return fenn.card(
        [
            fenn.row(
                [
                    fenn.icon(p.icon, size=20, color="green" if row.has_update else "accent"),
                    fenn.column(
                        [
                            fenn.text(_truncate(title_line, 28), bold=True),
                            fenn.text(
                                _truncate(author_line, 32),
                                size="small",
                                color=st_col if row.has_update or row.installed else "dim",
                            ),
                        ],
                        gap=1,
                    ),
                    fenn.spacer(),
                    trailing,
                ],
                gap=8,
                align="center",
            ),
            fenn.text(_truncate(p.description, 108), size="small", color="text", wrap=True),
            fenn.text(meta, size="small", color="dim"),
            fenn.row(
                [
                    fenn.button(f"detail:{p.slug}", label="Details", icon="magnifying-glass"),
                    fenn.spacer(),
                    fenn.button(
                        f"install:{p.slug}",
                        label=btn_label,
                        icon=btn_icon,
                        primary=primary,
                    ),
                ],
                gap=8,
                align="center",
            ),
        ],
        padding=10,
        gap=6,
    )


def _build_local_card(inst: InstalledPlugin) -> dict[str, Any]:
    surfaces = "Notch + Taskbar" if (inst.notch and inst.taskbar) else ("Taskbar" if inst.taskbar else "Notch")
    return fenn.card(
        [
            fenn.row(
                [
                    fenn.icon("package", size=18, color="dim"),
                    fenn.column(
                        [
                            fenn.text(_truncate(f"{inst.name} v{inst.version or '?'}", 28), bold=True),
                            fenn.text(_truncate(f"id: {inst.plugin_id} · {surfaces}", 34), size="small", color="dim"),
                        ],
                        gap=1,
                    ),
                    fenn.spacer(),
                    fenn.text("Local", size="small", color="dim"),
                ],
                gap=8,
                align="center",
            ),
            fenn.text("Not listed in live catalogue (sideloaded or development plugin).", size="small", color="dim", wrap=True),
        ],
        padding=10,
        gap=6,
    )


def _build_detail_view(snap: StoreSnapshot, content_w: int) -> dict[str, Any]:
    slug = snap.selected_slug or ""
    detail = snap.selected_detail
    summary = detail.plugin if detail is not None else next(
        (r.plugin for r in snap.all_plugins if r.plugin.slug == slug),
        None,
    )

    if summary is None:
        return fenn.column(
            [
                fenn.row(
                    [fenn.button("back_catalog", label="Back to Store", icon="arrow-left")],
                    gap=8,
                ),
                fenn.card(
                    [
                        fenn.text(
                            "Loading plugin details…"
                            if snap.detail_loading
                            else (snap.error_message or f"Details unavailable for '{slug}'."),
                            color="red" if snap.error_kind == "schema" else "dim",
                            wrap=True,
                        )
                    ],
                    padding=12,
                    gap=8,
                ),
            ],
            gap=10,
            scroll=True,
            id=f"detail_scroll:{slug}",
        )

    installed = snap.selected_installed
    has_update = bool(installed and any(r.plugin.slug == slug and r.has_update for r in snap.all_plugins))
    row_view = PluginRowView(
        plugin=summary,
        installed=installed,
        has_update=has_update,
        avatar_path=snap.selected_avatar_path,
        install_uri=detail.install_uri if detail else None,
    )
    btn_label, btn_icon, primary = _install_cta(row_view)

    # Keep only a single primary CTA after spacer() so right-to-left spacing stays uniform.
    top_bar: list[dict[str, Any]] = [
        fenn.button("back_catalog", label="Back", icon="arrow-left"),
        fenn.button(f"open_web:{slug}", label="Website", icon="globe"),
    ]
    if summary.repo_url:
        top_bar.append(fenn.button(f"open_github:{slug}", label="GitHub", icon="github-logo"))
    top_bar.extend(
        [
            fenn.spacer(),
            fenn.button(f"install:{slug}", label=btn_label, icon=btn_icon, primary=primary),
        ]
    )

    avatar_node = (
        fenn.image(path=snap.selected_avatar_path, width=36, height=36, rounding=18)
        if snap.selected_avatar_path
        else fenn.icon(summary.icon, size=26, color="accent")
    )

    subtitle_parts = [
        f"by {summary.author_name}",
        summary.category,
        summary.runtime,
        _surface_label(summary),
    ]
    if installed:
        subtitle_parts.append(f"Installed v{installed.version}")

    hero_stats = f"{_row_rating_text(summary)}  ·  {_format_count(summary.installs)} installs"
    if detail and detail.installs_7d is not None:
        hero_stats += f" ({detail.installs_7d} this week)"
    if summary.badge_label:
        hero_stats += f"  ·  {summary.badge_label}"

    body: list[dict[str, Any]] = [
        fenn.row(top_bar, gap=8, align="center"),
        fenn.card(
            [
                fenn.row(
                    [
                        avatar_node,
                        fenn.column(
                            [
                                fenn.text(_truncate(f"{summary.name} v{summary.version}", 38), size="title", bold=True),
                                fenn.text(_truncate(" · ".join(subtitle_parts), 54), size="small", color="dim"),
                            ],
                            gap=2,
                        ),
                        fenn.spacer(),
                        fenn.icon(
                            "seal-check" if summary.author_verified else summary.icon,
                            size=20,
                            color="teal" if summary.author_verified else ("green" if has_update else "accent"),
                            tooltip="Verified creator" if summary.author_verified else summary.category,
                        ),
                    ],
                    gap=10,
                    align="center",
                ),
                fenn.text(hero_stats, size="small", color="green" if has_update else "accent", bold=True),
                fenn.text(summary.description, size="body", wrap=True),
            ],
            padding=12,
            gap=6,
        ),
    ]

    if snap.error_kind == "network":
        body.append(
            fenn.text(
                snap.error_message or "Could not refresh details from fenn.click",
                size="small",
                color="orange",
                wrap=True,
            )
        )

    if detail is not None:
        stats_line = (
            f"Size: {detail.size}  ·  Mode: {detail.mode}"
            + (f" ({detail.interval}s)" if detail.interval else "")
            + (f"  ·  ★ {detail.stars} stars" if detail.stars is not None else "")
            + (f"  ·  Licence: {detail.license_name}" if detail.license_name else "")
        )
        manifest_children: list[dict[str, Any]] = [
            fenn.text("Runtime & Manifest", size="small", color="accent", bold=True),
            fenn.text(stats_line, size="small", color="dim", wrap=True),
        ]
        if detail.run:
            manifest_children.append(
                fenn.text(f"Command: {' '.join(detail.run)}", size="small", mono=True, wrap=True)
            )
        if detail.toml_text:
            manifest_children.append(fenn.divider())
            manifest_children.append(
                fenn.text(detail.toml_text, size="small", mono=True, color="dim", wrap=True)
            )
        body.append(fenn.card(manifest_children, padding=10, gap=5))

        if summary.details:
            body.append(
                fenn.card(
                    [
                        fenn.text("Setup & Notes", size="small", color="accent", bold=True),
                        fenn.text(summary.details, size="small", color="text", wrap=True),
                    ],
                    padding=10,
                    gap=5,
                )
            )

        if detail.versions:
            ver_nodes: list[dict[str, Any]] = [
                fenn.text("Version History", size="small", color="accent", bold=True)
            ]
            for ver in detail.versions[:5]:
                note = ver.changes or "Approved release"
                ver_nodes.append(
                    fenn.text(
                        f"v{ver.version} ({_format_date_ms(ver.at)}) · {note}",
                        size="small",
                        color="dim",
                        wrap=True,
                    )
                )
            body.append(fenn.card(ver_nodes, padding=10, gap=4))

        if detail.more:
            more_cards = [
                fenn.card(
                    [
                        fenn.row(
                            [
                                fenn.icon(rel.icon, size=16, color="accent"),
                                fenn.column(
                                    [
                                        fenn.text(_truncate(rel.name, 22), bold=True),
                                        fenn.text(
                                            f"{_format_count(rel.installs)} installs",
                                            size="small",
                                            color="dim",
                                        ),
                                    ],
                                    gap=1,
                                ),
                                fenn.spacer(),
                                fenn.button(
                                    f"more_detail:{rel.slug}",
                                    label="Open",
                                    icon="arrow-square-out",
                                ),
                            ],
                            gap=8,
                            align="center",
                        ),
                        fenn.text(_truncate(rel.description, 85), size="small", color="dim", wrap=True),
                    ],
                    padding=8,
                    gap=4,
                )
                for rel in detail.more[:4]
                if rel.slug != slug
            ]
            if more_cards:
                cols = 2 if content_w >= 480 else 1
                body.append(fenn.text(f"More by {summary.author_name}", size="small", color="accent", bold=True))
                body.append(fenn.grid(cols, more_cards, gap=8))
    else:
        loading_msg = (
            "Fetching live manifest, changelog, and install payload from fenn.click…"
            if snap.detail_loading
            else "Click Install to fetch manifest and install with Fenn."
        )
        body.append(fenn.card([fenn.text(loading_msg, size="small", color="dim", wrap=True)], padding=10, gap=4))

    return fenn.column(body, gap=8, scroll=True, id=f"detail_scroll:{slug}")


def _settings_section(title: str, children: list[dict[str, Any]]) -> dict[str, Any]:
    return fenn.card([fenn.text(title, size="small", color="accent", bold=True)] + children, padding=12, gap=8)


def _build_settings_view(snap: StoreSnapshot) -> list[dict[str, Any]]:
    bar_idx = BAR_MODES.index(snap.bar_mode) if snap.bar_mode in BAR_MODES else 0
    interval_vals = [m for _, m in SYNC_INTERVAL_CHOICES]
    interval_labels = [lbl for lbl, _ in SYNC_INTERVAL_CHOICES]
    interval_idx = interval_vals.index(snap.sync_interval_mins) if snap.sync_interval_mins in interval_vals else 1

    taskbar_items: list[dict[str, Any]] = [
        fenn.toggle(
            "sett:taskbar_enabled",
            value=snap.taskbar_enabled,
            label="Show Plugin Installer on Fenn taskbar",
        ),
        fenn.toggle(
            "sett:taskbar_only_on_updates",
            value=snap.taskbar_only_on_updates,
            label="Only show taskbar icon when updates are available",
        ),
        fenn.row(
            [
                fenn.text("Taskbar pill style"),
                fenn.spacer(),
                fenn.chips("sett:bar_mode", list(BAR_MODES), selected=bar_idx),
            ],
            gap=8,
            align="center",
        ),
    ]
    if not snap.host_taskbar_available:
        taskbar_items.append(
            fenn.text(
                "Fenn's taskbar is currently disabled in Fenn host settings.",
                size="small",
                color="orange",
                wrap=True,
            )
        )
    elif snap.taskbar_enabled and snap.taskbar_only_on_updates:
        if not snap.check_updates:
            taskbar_items.append(
                fenn.text(
                    "Update checks are disabled above, so the taskbar icon will stay hidden.",
                    size="small",
                    color="orange",
                    wrap=True,
                )
            )
        elif snap.updates_count == 0:
            taskbar_items.append(
                fenn.text(
                    "Hidden on taskbar right now because all installed plugins are up to date.",
                    size="small",
                    color="dim",
                    wrap=True,
                )
            )

    sync_items: list[dict[str, Any]] = [
        fenn.toggle(
            "sett:check_updates",
            value=snap.check_updates,
            label="Check installed plugins for live updates",
        ),
        fenn.toggle(
            "sett:auto_sync",
            value=snap.auto_sync,
            label="Auto-sync live catalogue when opening Store surfaces",
        ),
        fenn.row(
            [
                fenn.text("Auto-sync threshold"),
                fenn.spacer(),
                fenn.chips("sett:sync_interval", interval_labels, selected=interval_idx),
            ],
            gap=8,
            align="center",
        ),
    ]

    privacy_items: list[dict[str, Any]] = [
        fenn.toggle(
            "sett:show_avatars",
            value=snap.show_avatars,
            label="Load developer avatars from GitHub and fenn.click",
        ),
        fenn.divider(),
        fenn.text(
            f"Live status: {_format_time_ago(snap.fetched_at)}  ·  "
            f"{snap.total_count} listed  ·  {snap.installed_count} local  ·  "
            f"{snap.avatar_cache_count} cached avatars",
            size="small",
            color="dim",
            wrap=True,
        ),
        fenn.text(
            f"Plugins folder: {snap.plugins_dir_path}",
            size="small",
            mono=True,
            color="faint",
            wrap=True,
        ),
        fenn.row(
            [
                fenn.button("sett:sync_now", label="Sync Now", icon="arrow-clockwise", primary=True),
                fenn.button("act:open_folder", label="Plugins Folder", icon="folder-open"),
                fenn.spacer(),
                fenn.button("sett:clear_cache", label="Clear Cache", icon="trash"),
            ],
            gap=8,
            align="center",
        ),
    ]

    return [
        _settings_section("Updates & Live Sync", sync_items),
        _settings_section("Taskbar Integration", taskbar_items),
        _settings_section("Privacy & Cache", privacy_items),
    ]


def build_page(snap: StoreSnapshot, inner_width: int = 608, inner_height: int = 432) -> dict[str, Any]:
    """Builds the responsive Notch Page across Store, Installed, Updates, Settings, and Detail views."""
    del inner_height
    w = max(280, int(inner_width))
    content_w = max(240, w - 24)
    cols = 2 if content_w >= 480 else 1

    if snap.error_kind == "schema":
        return fenn.column(
            [
                _schema_error_card("page_"),
                fenn.card(
                    [
                        fenn.text("Why am I seeing this?", bold=True),
                        fenn.text(
                            "Plugin Installer pulls live from fenn.click rather than shipping a static list. "
                            "Because the site's schema or endpoint handling changed, install links are paused until an update is available.",
                            size="small",
                            color="dim",
                            wrap=True,
                        ),
                    ],
                    padding=10,
                    gap=4,
                ),
            ],
            gap=10,
            scroll=True,
            id="page_scroll",
        )

    if snap.selected_slug:
        return _build_detail_view(snap, content_w=content_w)

    tab_idx = PAGE_TABS.index(snap.active_tab) if snap.active_tab in PAGE_TABS else 0
    top_tabs = fenn.chips("page_tab", list(PAGE_TABS), selected=tab_idx)

    sync_status = (
        "Syncing…"
        if snap.loading
        else (
            "Offline"
            if snap.error_kind == "network"
            else _format_time_short(snap.fetched_at)
        )
    )
    sync_color = (
        "accent" if snap.loading else ("orange" if snap.error_kind == "network" else "green")
    )

    if snap.updates_count > 0 and snap.active_tab != "Updates":
        right_header: dict[str, Any] = fenn.button(
            "filter_updates",
            label=f"{snap.updates_count} update{'s' if snap.updates_count != 1 else ''}",
            icon="download",
            primary=True,
        )
    else:
        meta_label = f"{snap.total_count} live · {snap.installed_count} local"
        right_header = fenn.text(
            f"{meta_label} · {sync_status}",
            size="small",
            color=sync_color if (snap.loading or snap.error_kind == "network") else "dim",
            bold=bool(snap.loading or snap.error_kind == "network"),
            tooltip=_format_time_ago(snap.fetched_at),
        )

    header_row = fenn.row(
        [top_tabs, fenn.spacer(), right_header],
        gap=8,
        align="center",
    )

    if snap.active_tab == "Settings":
        return fenn.column(
            [header_row] + _build_settings_view(snap),
            gap=8,
            scroll=True,
            id="settings_scroll",
        )

    # Keep search input directly inside the scrolling column at a stable slot so focus never resets on typing.
    body: list[dict[str, Any]] = [
        header_row,
        fenn.text_input(
            "search_query",
            value=snap.search_query,
            hint="Search plugins by name, creator, runtime, or description…",
            width=content_w,
            live=True,
        ),
    ]

    has_active_filter = bool(
        snap.search_query.strip()
        or (snap.active_tab == "Store" and (snap.category != "All" or snap.surface != "All"))
    )

    if snap.active_tab == "Store":
        cat_idx = CATEGORIES.index(snap.category) if snap.category in CATEGORIES else 0
        surf_idx = SURFACE_FILTERS.index(snap.surface) if snap.surface in SURFACE_FILTERS else 0
        sort_idx = SORT_MODES.index(snap.sort_mode) if snap.sort_mode in SORT_MODES else 0
        body.extend(
            [
                fenn.chips("cat_chips", list(CATEGORIES), selected=cat_idx),
                fenn.chips("surf_chips", list(SURFACE_FILTERS), selected=surf_idx),
                fenn.chips("sort_chips", list(SORT_MODES), selected=sort_idx),
            ]
        )

    if snap.active_tab == "Updates" and not snap.check_updates:
        body.append(
            fenn.card(
                [
                    fenn.text("Update checks are disabled", bold=True),
                    fenn.text(
                        "Turn on live update checking to compare installed plugins against fenn.click releases.",
                        size="small",
                        color="dim",
                        wrap=True,
                    ),
                    fenn.row(
                        [
                            fenn.button("sett:enable_updates", label="Enable Update Checks", icon="download", primary=True),
                            fenn.spacer(),
                            fenn.button("go_settings", label="Settings", icon="gear"),
                        ],
                        gap=8,
                        align="center",
                    ),
                ],
                padding=12,
                gap=8,
            )
        )
        return fenn.column(body, gap=8, scroll=True, id="updates_scroll")

    if snap.error_kind == "network" and not snap.all_plugins:
        body.append(
            fenn.card(
                [
                    fenn.row(
                        [
                            fenn.icon("warning-circle", size=20, color="orange"),
                            fenn.text("Could not load live catalogue from fenn.click", bold=True, color="orange"),
                        ],
                        gap=8,
                        align="center",
                    ),
                    fenn.text(snap.error_message or "Check internet connectivity.", size="small", color="dim", wrap=True),
                    fenn.row(
                        [
                            fenn.button("page_retry", label="Retry Sync", icon="arrow-clockwise", primary=True),
                            fenn.spacer(),
                            fenn.button("page_site", label="Open fenn.click/plugins", icon="arrow-square-out"),
                        ],
                        gap=8,
                        align="center",
                    ),
                ],
                padding=12,
                gap=8,
            )
        )
    elif snap.loading and not snap.all_plugins:
        body.append(
            fenn.card(
                [
                    fenn.row(
                        [
                            fenn.icon("storefront", size=20, color="accent"),
                            fenn.text("Fetching live catalogue from fenn.click…", bold=True),
                        ],
                        gap=8,
                        align="center",
                    ),
                    fenn.text(
                        "New approved plugins and updates appear automatically with no rebuild required.",
                        size="small",
                        color="dim",
                        wrap=True,
                    ),
                ],
                padding=12,
                gap=6,
            )
        )
    else:
        shown = (
            snap.visible_plugins
            if (snap.show_all or has_active_filter or snap.active_tab != "Store")
            else snap.visible_plugins[:DEFAULT_VISIBLE_LIMIT]
        )

        count_caption = f"Showing {len(shown)} of {len(snap.visible_plugins)} plugins"
        if has_active_filter:
            body.append(
                fenn.row(
                    [
                        fenn.text(count_caption, size="small", color="dim"),
                        fenn.spacer(),
                        fenn.button("clear_filters", label="Reset filters", icon="arrow-clockwise"),
                    ],
                    gap=8,
                    align="center",
                )
            )

        if shown:
            cards = [_build_browse_card(row) for row in shown]
            body.append(fenn.grid(cols, cards, gap=8))
            if len(snap.visible_plugins) > len(shown):
                body.append(
                    fenn.button(
                        "show_all_btn",
                        label=f"Show all {len(snap.visible_plugins)} plugins",
                        icon="package",
                        width=0,
                    )
                )
        elif snap.active_tab != "Installed" or not snap.local_only_plugins:
            if snap.active_tab == "Updates":
                empty_title = "All installed plugins are up to date"
                empty_sub = f"Checked against live fenn.click versions ({_format_time_ago(snap.fetched_at)})."
                empty_btn = fenn.button("page_retry", label="Check Again", icon="arrow-clockwise")
            elif snap.active_tab == "Installed":
                if snap.search_query.strip():
                    empty_title = "No installed plugins matched"
                    empty_sub = "Try clearing your search query to see all installed plugins."
                    empty_btn = fenn.button("clear_empty", label="Clear Search", icon="storefront")
                else:
                    empty_title = "No installed marketplace plugins matched"
                    empty_sub = "Install any plugin from Store or open your local plugins folder."
                    empty_btn = fenn.button("act:open_folder", label="Open Plugins Folder", icon="folder-open")
            else:
                empty_title = "No plugins matched your filters"
                empty_sub = "Try clearing your search query or switching category or surface filters."
                empty_btn = fenn.button("clear_empty", label="Show All Live Plugins", icon="storefront")

            body.append(
                fenn.card(
                    [
                        fenn.text(empty_title, bold=True),
                        fenn.text(empty_sub, size="small", color="dim", wrap=True),
                        empty_btn,
                    ],
                    padding=12,
                    gap=8,
                )
            )

        if snap.active_tab == "Installed" and snap.local_only_plugins:
            body.append(
                fenn.text(
                    f"Local / Sideloaded ({len(snap.local_only_plugins)})",
                    size="small",
                    color="dim",
                    bold=True,
                )
            )
            local_cards = [_build_local_card(inst) for inst in snap.local_only_plugins]
            body.append(fenn.grid(cols, local_cards, gap=8))

    scroll_id = f"tab_{snap.active_tab.lower()}_scroll"
    return fenn.column(body, gap=8, scroll=True, id=scroll_id)

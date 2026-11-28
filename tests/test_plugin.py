"""Comprehensive unit, settings, and Fenn renderer invariant tests for Plugin Installer."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from plugin_installer.marketplace import (  # noqa: E402
    AvatarCache,
    ConvexMarketplaceClient,
    NetworkError,
    _unwrap_convex,
    scan_installed_plugins,
)
from plugin_installer.models import (  # noqa: E402
    PluginRowView,
    SchemaMismatchError,
    build_fenn_install_uri,
    compare_versions,
    parse_catalog_list,
    parse_marketplace_plugin,
    parse_plugin_detail,
    sanitize_phosphor_icon,
    sort_plugins,
)
from plugin_installer.state import SCHEMA_CHANGED_BANNER, StoreController  # noqa: E402
from plugin_installer.views import (  # noqa: E402
    build_bar,
    build_bar_menu,
    build_page,
    build_popup,
    build_preview,
    build_tile,
)


BIG_CONTROLS = {"input", "list", "chips", "slider"}


def _sample_raw_plugin(
    slug: str = "device-battery",
    name: str = "Device Battery",
    category: str = "System",
    version: str = "2.1.1",
    official: bool = False,
    taskbar: bool = True,
    notch: bool = True,
    featured: int | None = None,
    score: float = 120.0,
    trend: float = 15.0,
    installs: int = 850,
    rating: float | None = 4.9,
    rating_count: int = 18,
    reviewed_at: int = 1_795_000_000_000,
    updated_at: int | None = None,
) -> dict:
    return {
        "slug": slug,
        "name": name,
        "icon": "BatteryHigh",
        "version": version,
        "description": f"{name} live description",
        "details": "Works on Windows with zero dependencies.",
        "runtime": "Python",
        "category": category,
        "official": official,
        "taskbar": taskbar,
        "notch": notch,
        "featured": featured,
        "reviewedAt": reviewed_at,
        "submittedAt": reviewed_at - 1_000_000,
        "updatedAt": updated_at,
        "repoOwner": None if official else "oscard-06",
        "repoName": None if official else f"fenn-{slug}",
        "repoUrl": None if official else f"https://github.com/oscard-06/fenn-{slug}",
        "repoPath": None,
        "branch": None if official else "main",
        "commit": None if official else "abc123def",
        "stats": {
            "score": score,
            "trend": trend,
            "installs": installs,
            "installs7d": 42,
            "rating": rating,
            "ratingCount": rating_count,
        },
        "dev": {
            "name": "Oscar",
            "avatar": "https://avatars.githubusercontent.com/u/1?v=4",
            "verified": True,
            "handle": "oscard-06",
        },
    }


def _collect_nodes(node) -> list[dict]:
    if not isinstance(node, dict):
        return []
    out = [node]
    for child in node.get("children") or ():
        out.extend(_collect_nodes(child))
    return out


class MemoryStore:
    def __init__(self) -> None:
        self.data: dict = {}

    def load(self, name: str, default=None):
        return self.data.get(name, default)

    def save(self, name: str, value) -> None:
        self.data[name] = value


class FakeClient:
    def __init__(self, plugins=None, details=None, list_error=None, detail_error=None) -> None:
        self.plugins = plugins if plugins is not None else []
        self.details = details if details is not None else {}
        self.list_error = list_error
        self.detail_error = detail_error

    def list_approved(self):
        if self.list_error:
            raise self.list_error
        return list(self.plugins)

    def get_by_slug(self, slug: str):
        if self.detail_error:
            raise self.detail_error
        if slug not in self.details:
            raise NetworkError(f"Missing {slug}")
        return self.details[slug]


class TestModels(unittest.TestCase):
    def test_sanitize_icon_and_category_resilience(self) -> None:
        self.assertEqual(sanitize_phosphor_icon("BatteryHigh"), "battery-high")
        self.assertEqual(sanitize_phosphor_icon("cloud_sun"), "cloud-sun")
        self.assertEqual(sanitize_phosphor_icon(None, "Developer"), "code")

        raw = _sample_raw_plugin(category="BrandNewFutureCategory")
        parsed = parse_marketplace_plugin(raw, now_ms=1_795_100_000_000)
        self.assertEqual(parsed.category, "Other")
        self.assertEqual(parsed.icon, "battery-high")
        self.assertEqual(parsed.badge_label, "New")

    def test_schema_validation_raises_on_breaking_payload(self) -> None:
        with self.assertRaises(SchemaMismatchError):
            parse_catalog_list([])
        with self.assertRaises(SchemaMismatchError):
            parse_catalog_list({"not": "a list"})
        bad = _sample_raw_plugin()
        del bad["stats"]
        with self.assertRaises(SchemaMismatchError):
            parse_marketplace_plugin(bad)

        bad_detail = _sample_raw_plugin()
        bad_detail["run"] = "not-a-list"
        with self.assertRaises(SchemaMismatchError):
            parse_plugin_detail(bad_detail)

    def test_install_uri_builders(self) -> None:
        self.assertEqual(
            build_fenn_install_uri("hello-world", True, None, None),
            "fenn://install?example=hello-world",
        )
        uri = build_fenn_install_uri(
            "volume-mixer",
            False,
            "oscard-06",
            "fenn-volume_mixer",
            commit="deadbeef",
            repo_path="plugins/mixer",
        )
        self.assertEqual(
            uri,
            "fenn://install?repo=oscard-06%2Ffenn-volume_mixer&id=volume-mixer&ref=deadbeef&path=plugins%2Fmixer",
        )

    def test_compare_versions_and_sorting(self) -> None:
        self.assertTrue(compare_versions("1.10.0", "1.2.0"))
        self.assertTrue(compare_versions("v2.0.0", "1.9.9"))
        self.assertFalse(compare_versions("1.2.0", "1.2.0"))
        self.assertFalse(compare_versions("1.0.0", "1.0.1"))

        now_ms = 1_795_500_000_000
        a = parse_marketplace_plugin(
            _sample_raw_plugin("alpha", "Alpha", score=50, trend=90, installs=100, rating=4.1, rating_count=5, reviewed_at=now_ms - 10_000),
            now_ms=now_ms,
        )
        b = parse_marketplace_plugin(
            _sample_raw_plugin("beta", "Beta", score=200, trend=10, installs=900, rating=5.0, rating_count=20, reviewed_at=now_ms),
            now_ms=now_ms,
        )
        rows = [
            PluginRowView(plugin=a, installed=None, has_update=False, avatar_path=None, install_uri=None),
            PluginRowView(plugin=b, installed=None, has_update=False, avatar_path=None, install_uri=None),
        ]
        self.assertEqual([r.plugin.slug for r in sort_plugins(rows, "Popular")], ["beta", "alpha"])
        self.assertEqual([r.plugin.slug for r in sort_plugins(rows, "Trending")], ["alpha", "beta"])
        self.assertEqual([r.plugin.slug for r in sort_plugins(rows, "A-Z")], ["alpha", "beta"])
        self.assertEqual([r.plugin.slug for r in sort_plugins(rows, "Installs")], ["beta", "alpha"])
        self.assertEqual([r.plugin.slug for r in sort_plugins(rows, "Newest")], ["beta", "alpha"])
        self.assertEqual([r.plugin.slug for r in sort_plugins(rows, "Top Rated")], ["beta", "alpha"])


class TestMarketplaceAndScanner(unittest.TestCase):
    def test_convex_unwrap_handles_errors(self) -> None:
        ok = _unwrap_convex(json.dumps({"status": "success", "value": [1, 2]}).encode("utf-8"), "plugins:listApproved")
        self.assertEqual(ok, [1, 2])
        with self.assertRaises(SchemaMismatchError):
            _unwrap_convex(b'{"status":"error","errorMessage":"No function"}', "plugins:listApproved")
        with self.assertRaises(SchemaMismatchError):
            _unwrap_convex(b"<html>not json</html>", "plugins:listApproved")

    def test_http_errors_map_cleanly(self) -> None:
        client = ConvexMarketplaceClient()
        err_400 = urllib.error.HTTPError("https://example.invalid", 400, "Bad Request", None, None)
        with patch("urllib.request.urlopen", side_effect=err_400):
            with self.assertRaises(SchemaMismatchError):
                client.list_approved()

        err_net = urllib.error.URLError("DNS down")
        with patch("urllib.request.urlopen", side_effect=err_net):
            with self.assertRaises(NetworkError):
                client.list_approved()

        class FakeResp:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return b'{"status":"success","value":null}'

        with patch("urllib.request.urlopen", return_value=FakeResp()):
            with self.assertRaises(NetworkError):
                client.get_by_slug("removed-plugin")

    def test_scan_installed_plugins(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plug = root / "ai-usage"
            plug.mkdir()
            (plug / "plugin.toml").write_text(
                'id = "ai-usage"\nname = "AI Usage"\nversion = "1.2.0"\n[taskbar]\npopup_width = 400\n',
                encoding="utf-8",
            )
            found = scan_installed_plugins(extra_dirs=[root])
            self.assertIn("ai-usage", found)
            self.assertEqual(found["ai-usage"].version, "1.2.0")
            self.assertTrue(found["ai-usage"].taskbar)


class TestControllerSettingsAndViews(unittest.TestCase):
    def _build_controller(self, plugins=None, details=None, list_error=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        avatars = AvatarCache(tmp.name)
        store = MemoryStore()
        installed_root = Path(tmp.name) / "plugins"
        installed_root.mkdir()
        (installed_root / "volume-mixer").mkdir()
        (installed_root / "volume-mixer" / "plugin.toml").write_text(
            'id = "volume-mixer"\nname = "Volume Mixer"\nversion = "1.0.0"\n[taskbar]\npopup_width = 400\n',
            encoding="utf-8",
        )
        (installed_root / "local-dev").mkdir()
        (installed_root / "local-dev" / "plugin.toml").write_text(
            'id = "local-dev"\nname = "Local Dev"\nversion = "0.1.0"\n',
            encoding="utf-8",
        )
        client = FakeClient(plugins=plugins, details=details, list_error=list_error)
        ctrl = StoreController(
            client=client,
            avatars=avatars,
            store=store,
            scanner=lambda: scan_installed_plugins([installed_root]),
            clock=lambda: 1_795_500_000.0,
            plugins_dir=str(installed_root),
        )
        return ctrl

    def _assert_renderer_invariants(self, page_or_popup_tree: dict, require_root_scroll: bool = True) -> None:
        if require_root_scroll:
            self.assertTrue(page_or_popup_tree.get("scroll"))
        for node in _collect_nodes(page_or_popup_tree):
            txt = node.get("text")
            if isinstance(txt, str):
                self.assertNotIn("\u2713", txt)
            if node.get("type") == "row":
                children = node.get("children") or []
                spacer_idx = next(
                    (i for i, c in enumerate(children) if c.get("type") == "spacer"),
                    None,
                )
                if spacer_idx is not None:
                    self.assertLessEqual(len(children) - spacer_idx - 1, 1)
                if node.get("align") == "center":
                    for c in children:
                        self.assertNotEqual(c.get("type"), "input")
                        self.assertFalse(c.get("wrap"))

        ids = [n["id"] for n in _collect_nodes(page_or_popup_tree) if "id" in n]
        self.assertEqual(len(ids), len(set(ids)))

    def test_tabs_settings_and_schema_drift_banner(self) -> None:
        now_ms = 1_795_500_000_000
        p1 = parse_marketplace_plugin(_sample_raw_plugin("volume-mixer", "Volume Mixer", version="1.2.0", category="Media"), now_ms)
        p2 = parse_marketplace_plugin(_sample_raw_plugin("grab", "Grab", version="1.1.0", category="Productivity", taskbar=False), now_ms)
        d1 = parse_plugin_detail(
            {
                **_sample_raw_plugin("volume-mixer", "Volume Mixer", version="1.2.0", category="Media"),
                "size": "wide",
                "mode": "live",
                "run": ["python", "main.py"],
                "toml": 'id = "volume-mixer"\nversion = "1.2.0"',
                "versions": [{"version": "1.2.0", "at": now_ms, "changes": "App icons fix"}],
                "more": [{"slug": "grab", "name": "Grab", "icon": "download-simple", "description": "Fast clips", "stats": {"installs": 100}}],
            },
            now_ms=now_ms,
        )
        ctrl = self._build_controller(plugins=[p1, p2], details={"volume-mixer": d1})
        ctrl.fetch_catalog_sync()

        snap = ctrl.build_snapshot()
        self.assertEqual(snap.total_count, 2)
        self.assertEqual(snap.updates_count, 1)
        self.assertEqual(snap.installed_count, 2)
        self.assertEqual([l.plugin_id for l in snap.local_only_plugins], ["local-dev"])
        self._assert_renderer_invariants(build_page(snap, 608, 432))

        ctrl.set_tab("Updates")
        self.assertEqual([r.plugin.slug for r in ctrl.build_snapshot().visible_plugins], ["volume-mixer"])
        self._assert_renderer_invariants(build_page(ctrl.build_snapshot(), 608, 432))

        ctrl.set_tab("Installed")
        installed_tree = build_page(ctrl.build_snapshot(), 608, 432)
        self._assert_renderer_invariants(installed_tree)
        self.assertIn("Local Dev v0.1.0", [n.get("text", "") for n in _collect_nodes(installed_tree)])

        ctrl.set_check_updates(False)
        quiet_snap = ctrl.build_snapshot()
        self.assertEqual(quiet_snap.updates_count, 0)
        ctrl.set_tab("Updates")
        self._assert_renderer_invariants(build_page(ctrl.build_snapshot(), 608, 432))

        ctrl.set_tab("Settings")
        settings_tree = build_page(ctrl.build_snapshot(), 608, 432)
        self._assert_renderer_invariants(settings_tree)
        setting_ids = {n["id"] for n in _collect_nodes(settings_tree) if "id" in n}
        self.assertTrue(
            {
                "sett:check_updates",
                "sett:taskbar_enabled",
                "sett:taskbar_only_on_updates",
                "sett:auto_sync",
                "sett:bar_mode",
                "sett:sync_interval",
                "sett:show_avatars",
            }.issubset(setting_ids)
        )

        ctrl.set_bar_mode("Minimal")
        self.assertLessEqual(len(build_bar(ctrl.build_snapshot())[0]["text"]), 14)

        # Switching search query back and forth on Store keeps root scroll and zero layout bugs.
        ctrl.set_tab("Store")
        self._assert_renderer_invariants(build_page(ctrl.build_snapshot(), 608, 432))
        ctrl.set_search("vol")
        self._assert_renderer_invariants(build_page(ctrl.build_snapshot(), 608, 432))
        ctrl.clear_filters()

        ctrl.open_detail("volume-mixer")
        ctrl.fetch_detail_sync("volume-mixer")
        self._assert_renderer_invariants(build_page(ctrl.build_snapshot(), 608, 432))

        ctrl._client.list_error = SchemaMismatchError("Field renamed")
        ctrl.fetch_catalog_sync()
        err_snap = ctrl.build_snapshot()
        self.assertEqual(err_snap.error_kind, "schema")
        self.assertEqual(err_snap.error_message, SCHEMA_CHANGED_BANNER)

        for surface_tree in (
            build_tile(err_snap, "large", 104, 104),
            build_preview(err_snap, 276),
            build_popup(err_snap, 416),
            build_page(err_snap, 608, 432),
        ):
            texts = [n.get("text", "") for n in _collect_nodes(surface_tree)]
            self.assertIn(SCHEMA_CHANGED_BANNER, texts)

    def test_popup_menu_consistency_and_tile_invariants(self) -> None:
        now_ms = 1_795_500_000_000
        plugins = [
            parse_marketplace_plugin(_sample_raw_plugin(f"plug-{i}", f"Plugin {i}", version="1.0.0"), now_ms)
            for i in range(6)
        ]
        ctrl = self._build_controller(plugins=plugins)
        ctrl.fetch_catalog_sync()
        snap = ctrl.build_snapshot()

        for sz, w, h in (("small", 44, 44), ("wide", 104, 36), ("large", 104, 104)):
            tile = build_tile(snap, sz, w, h)
            for n in _collect_nodes(tile):
                self.assertNotIn(n.get("type"), BIG_CONTROLS)

        for n in _collect_nodes(build_preview(snap, 276)):
            self.assertNotIn(n.get("type"), BIG_CONTROLS)

        menu_ids = {item["id"] for item in build_bar_menu(snap)}
        self.assertIn("menu:open_page", menu_ids)
        self.assertIn("menu:open_installed", menu_ids)
        self.assertIn("menu:open_updates", menu_ids)
        self.assertIn("act:open_settings", menu_ids)
        self.assertIn("menu:toggle_updates", menu_ids)

        ctrl.set_category("Productivity")
        ctrl.set_popup_tab("Updates")
        pop_tree = build_popup(ctrl.build_snapshot(), 416)
        self._assert_renderer_invariants(pop_tree, require_root_scroll=False)
        # Keep search + filter pinned above the scrollable popup list.
        children = pop_tree.get("children") or []
        self.assertEqual(children[0].get("id"), "pop_search")
        self.assertEqual(children[1].get("id"), "pop_filter")
        self.assertTrue(children[-1].get("scroll"))

        # Ensure wide tile width adapts name truncation dynamically on resize.
        wide_resized = build_tile(snap, "large", 160, 120)
        wide_texts = [n.get("text", "") for n in _collect_nodes(wide_resized)]
        self.assertTrue(any("Plugin 0" in t for t in wide_texts))

        # Ensure popup header actions and body controls never collide on id or pass width=0.
        from main import POPUP_ACTIONS
        body_ids = {n["id"] for n in _collect_nodes(pop_tree) if "id" in n}
        action_ids = {a["id"] for a in POPUP_ACTIONS}
        self.assertEqual(body_ids & action_ids, set())
        for n in _collect_nodes(pop_tree):
            if n.get("type") == "button":
                self.assertNotEqual(n.get("width"), 0)

        ctrl.clear_cache()
        self.assertEqual(ctrl.build_snapshot().total_count, 0)

    def test_taskbar_only_on_updates_visibility_and_persistence(self) -> None:
        now_ms = 1_795_500_000_000
        plugin_v1 = parse_marketplace_plugin(
            _sample_raw_plugin("volume-mixer", "Volume Mixer", version="1.0.0", category="Media"),
            now_ms,
        )
        plugin_v2 = parse_marketplace_plugin(
            _sample_raw_plugin("volume-mixer", "Volume Mixer", version="1.1.0", category="Media"),
            now_ms,
        )
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        installed_root = Path(tmp.name) / "plugins"
        installed_root.mkdir()
        (installed_root / "volume-mixer").mkdir()
        (installed_root / "volume-mixer" / "plugin.toml").write_text(
            'id = "volume-mixer"\nname = "Volume Mixer"\nversion = "1.0.0"\n[taskbar]\npopup_width = 400\n',
            encoding="utf-8",
        )
        store = MemoryStore()
        client = FakeClient(plugins=[plugin_v1])
        ctrl = StoreController(
            client=client,
            avatars=AvatarCache(tmp.name),
            store=store,
            scanner=lambda: scan_installed_plugins([installed_root]),
            clock=lambda: 1_795_500_000.0,
            plugins_dir=str(installed_root),
        )
        ctrl.fetch_catalog_sync()

        snap = ctrl.build_snapshot()
        self.assertTrue(snap.taskbar_only_on_updates)
        self.assertEqual(snap.bar_mode, "Updates only")
        self.assertEqual(snap.updates_count, 0)
        self.assertFalse(ctrl.should_show_taskbar(snap))
        self.assertTrue(ctrl.should_show_taskbar(snap, popup_open=True))

        ctrl.set_taskbar_only_on_updates(False)
        always_snap = ctrl.build_snapshot()
        self.assertFalse(always_snap.taskbar_only_on_updates)
        self.assertTrue(ctrl.should_show_taskbar(always_snap))

        ctrl.set_taskbar_only_on_updates(True)
        snap = ctrl.build_snapshot()
        self.assertTrue(snap.taskbar_only_on_updates)
        self.assertFalse(ctrl.should_show_taskbar(snap))

        ctrl.set_tab("Settings")
        settings_tree = build_page(ctrl.build_snapshot(), 608, 432)
        self._assert_renderer_invariants(settings_tree)
        self.assertIn(
            "Hidden on taskbar right now because all installed plugins are up to date.",
            [n.get("text", "") for n in _collect_nodes(settings_tree)],
        )

        # Reloading retains the option and shows the taskbar item once updates arrive.
        client.plugins = [plugin_v2]
        reloaded = StoreController(
            client=client,
            avatars=AvatarCache(tmp.name),
            store=store,
            scanner=lambda: scan_installed_plugins([installed_root]),
            clock=lambda: 1_795_500_000.0,
            plugins_dir=str(installed_root),
        )
        self.assertTrue(reloaded.taskbar_only_on_updates)
        reloaded.fetch_catalog_sync()
        upd_snap = reloaded.build_snapshot()
        self.assertEqual(upd_snap.updates_count, 1)
        self.assertTrue(reloaded.should_show_taskbar(upd_snap))

        # Global taskbar toggle or host unavailability still hides the taskbar item even with updates.
        reloaded.set_taskbar_enabled(False)
        self.assertFalse(reloaded.should_show_taskbar(reloaded.build_snapshot(), popup_open=True))
        reloaded.set_taskbar_enabled(True)
        reloaded.host_taskbar_available = False
        self.assertFalse(reloaded.should_show_taskbar(reloaded.build_snapshot(), popup_open=True))

        # Disabling update checks while auto-hide is enabled keeps the icon hidden and explains why.
        reloaded.host_taskbar_available = True
        reloaded.set_check_updates(False)
        quiet_snap = reloaded.build_snapshot()
        self.assertEqual(quiet_snap.updates_count, 0)
        self.assertFalse(reloaded.should_show_taskbar(quiet_snap))
        reloaded.set_tab("Settings")
        quiet_settings = build_page(reloaded.build_snapshot(), 608, 432)
        self._assert_renderer_invariants(quiet_settings)
        self.assertIn(
            "Update checks are disabled above, so the taskbar icon will stay hidden.",
            [n.get("text", "") for n in _collect_nodes(quiet_settings)],
        )


if __name__ == "__main__":
    unittest.main()

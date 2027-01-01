import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agents import providers
from agents import discovery


class ProviderTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.claude_catalog = self.home / "claude" / "cache" / "model-catalog"
        self.codex_catalog = self.home / "codex" / "models_cache.json"
        self.enterContext(patch.dict(os.environ, {
            "CLAUDE_CONFIG_DIR": str(self.home / "claude"),
            "CODEX_HOME": str(self.home / "codex"),
            "LOCALAPPDATA": str(self.home / "local"),
        }))
        self.enterContext(patch("agents.discovery.shutil.which", side_effect={
            "claude": "fake-claude",
            "codex": "fake-codex",
        }.get))

    def write_catalog(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_providers_return_each_models_own_efforts(self):
        previous = self.claude_catalog / "previous-ccd.json"
        self.write_catalog(previous, {"catalog": {"config": {"models": []}}})
        os.utime(previous, (1, 1))
        self.write_catalog(self.claude_catalog / "current-ccd.json", {
            "catalog": {"config": {"models": [
                {
                    "id": "claude-test",
                    "runtime": {
                        "effort_levels": ["low", "medium", "high"],
                        "default_effort": "medium",
                    },
                },
                {"id": "claude-no-effort", "thinking": {"type": "none"}},
                {"id": "claude-disabled", "disabled": True, "thinking": {"type": "none"}},
            ]}},
        })
        self.write_catalog(self.codex_catalog, {"models": [
            {
                "slug": "codex-test",
                "visibility": "list",
                "supported_reasoning_levels": [{"effort": "medium"}, {"effort": "xhigh"}],
                "default_reasoning_level": "xhigh",
            },
            {
                "slug": "codex-hidden",
                "visibility": "hide",
                "supported_reasoning_levels": [{"effort": "medium"}],
                "default_reasoning_level": "medium",
            },
            {"slug": "codex-incomplete", "visibility": "list"},
        ]})

        with (patch("agents.discovery.subprocess.run") as run,
              patch("agents.discovery.supports_work", return_value=False)):
            claude, codex, antigravity = providers()
        run.assert_not_called()
        self.assertEqual(claude, {
            "id": "claude", "name": "Claude Code", "available": True, "reason": "", "closes": [],
            "models": [
                {"id": "claude-test", "efforts": ["low", "medium", "high"],
                 "default_effort": "medium", "write": False, "work": False},
                {"id": "claude-no-effort", "efforts": [], "default_effort": "", "write": False, "work": False},
            ],
        })
        self.assertEqual(codex, {
            "id": "codex", "name": "Codex", "available": True, "reason": "", "closes": [],
            "models": [
                {"id": "codex-test", "efforts": ["medium", "xhigh"],
                 "default_effort": "xhigh", "write": False, "work": False},
            ],
        })
        self.assertEqual(antigravity["id"], "antigravity")
        self.assertFalse(antigravity["available"])
        self.assertEqual(antigravity["models"], [])

    def test_write_requires_git_and_codex_stdio_support(self):
        self.write_catalog(self.codex_catalog, {"models": [{
            "slug": "codex-test", "visibility": "list", "supported_reasoning_levels": [],
        }]})
        with (patch("agents.discovery.shutil.which", side_effect=lambda name: name),
              patch("agents.discovery.supports_work", return_value=True),
              patch("agents.discovery.subprocess.run") as probe):
            probe.return_value = subprocess.CompletedProcess([], 0, stdout=b"--stdio")
            model = providers()[1]["models"][0]
            self.assertTrue(model["write"])
            self.assertTrue(model["work"])
            probe.assert_called_once()
            self.assertEqual(probe.call_args.args[0], ["codex", "app-server", "--help"])
            probe.return_value = subprocess.CompletedProcess([], 0, stdout=b"unsupported")
            self.assertFalse(providers()[1]["models"][0]["write"])

    def test_missing_or_invalid_catalogs_explain_unavailability(self):
        self.codex_catalog.parent.mkdir()
        self.codex_catalog.write_text("{", encoding="utf-8")

        for provider in providers()[:2]:
            with self.subTest(provider=provider["id"]):
                self.assertFalse(provider["available"])
                self.assertEqual(provider["models"], [])
                self.assertIn("kataloq", provider["reason"])

    def test_missing_cli_does_not_read_catalogs(self):
        with (
            patch("agents.discovery.shutil.which", return_value=None),
            patch("agents.discovery.Path.home", return_value=self.home),
            patch("agents.discovery._read_json") as read_json,
        ):
            results = providers()
        read_json.assert_not_called()
        for provider in results[:2]:
            with self.subTest(provider=provider["id"]):
                self.assertFalse(provider["available"])
                self.assertIn("CLI tapılmadı", provider["reason"])

    def test_gemini_models_are_grouped_by_effort(self):
        listing = ("Available models:\n"
                   "gemini-4-neon-xhigh      Gemini Neon (XHigh)\n"
                   "gemini-4-neon-low        Gemini Neon (Low)\r\n"
                   "gemini-4-neon-high       Gemini Neon (High)\n"
                   "gemini-pro-orchestrator  Orchestrator (Carbon)\n"
                   "claude-opus-5-5-high     Claude Opus 5.5 (High)\n")
        self.assertEqual(discovery._gemini_models(listing), [
            {"id": "gemini-4-neon", "efforts": ["low", "high", "xhigh"], "default_effort": "high",
             "write": False, "work": False},
            {"id": "gemini-pro-orchestrator", "efforts": [], "default_effort": "", "write": False, "work": False},
        ])
        self.assertEqual(discovery._gemini_models("authentication required"), [])

    def test_gemini_needs_a_checked_version_and_a_login(self):
        listing = b"gemini-4-neon-high  Gemini Neon (High)\n"

        def run(args, **kwargs):
            return subprocess.CompletedProcess(args, 0, stdout=b"agy 1.5.32" if args[1] == "--version" else listing)

        with (patch("agents.discovery._find_antigravity", return_value="agy.exe"),
              patch("agents.discovery._gemini_cache", {}),
              patch("agents.discovery.subprocess.run", side_effect=run) as probe):
            with patch("agents.discovery._GEMINI_VERSIONS", frozenset({(1, 4)})):
                self.assertIn("yoxlanmayıb", providers()[2]["reason"])
            with patch("agents.discovery._GEMINI_VERSIONS", frozenset({(1, 5)})):
                listing, known = b"", listing
                self.assertIn("agy login", providers()[2]["reason"])
                listing = known
                discovery._gemini_cache.clear()
                self.assertTrue(providers()[2]["available"])
                self.assertEqual(providers()[2]["models"][0]["id"], "gemini-4-neon")
            asked = [call.args[0][1] for call in probe.call_args_list]
            self.assertEqual(asked.count("models"), 2)  # the last answer was kept

    def test_codex_falls_back_to_store_installation(self):
        executable = self.home / "app" / "resources" / "codex.exe"
        executable.parent.mkdir(parents=True)
        executable.touch()
        with (
            patch("agents.discovery.sys.platform", "win32"),
            patch("agents.discovery.shutil.which", side_effect={
                "powershell.exe": "fake-powershell",
            }.get),
            patch("agents.discovery.subprocess.run", return_value=subprocess.CompletedProcess(
                [], 0, stdout=f"\ufeff{executable}\n",
            )) as run,
        ):
            self.assertEqual(discovery._find_codex(), str(executable))
        self.assertIn("Get-AppxPackage -Name OpenAI.Codex", run.call_args.args[0][-1])

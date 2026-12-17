import importlib.metadata
import re
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import URLError

import pytest
from errbot.utils import entry_point_plugins, find_roots

from elizabot import ElizaBot
from elizabot.eliza import Eliza, gReflections

pytest_plugins = ["errbot.backends.test"]


def _mock_urlopen_response(payload: bytes) -> MagicMock:
    response = MagicMock()
    response.read.return_value = payload
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    return response


class TestPackaging:
    def test_entry_point_registered(self):
        eps = importlib.metadata.entry_points(group="errbot.plugins")
        names = [ep.name for ep in eps]
        assert "elizabot" in names

        ep = next(ep for ep in eps if ep.name == "elizabot")
        plugin_cls = ep.load()
        assert plugin_cls is ElizaBot
        assert plugin_cls.__name__ == "ElizaBot"

    def test_entry_point_discovers_plug_file(self):
        paths = entry_point_plugins("errbot.plugins")
        plug_files = [Path(p) / "elizabot.plug" for p in paths if (Path(p) / "elizabot.plug").exists()]
        assert plug_files, "Expected elizabot.plug to be discoverable via errbot.plugins entry point"

    def test_repo_root_discovers_plug_file(self):
        repo_root = Path(__file__).resolve().parent.parent
        roots = find_roots(str(repo_root))
        expected = str(repo_root / "src" / "elizabot")
        assert expected in roots


class TestElizaCore:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("I am happy", "you are happy"),
            ("my computer", "your computer"),
            ("you are helping me", "me am helping you"),
            ("a long vacation", "a long vacation"),
        ],
    )
    def test_translate_reflections(self, text, expected):
        eliza = Eliza()
        assert eliza.translate(text, gReflections) == expected

    def test_respond_greeting(self):
        eliza = Eliza()
        assert re.search(r"Hi|Hello", eliza.respond("Hello"))

    def test_respond_preserves_spaces_and_reflections(self):
        eliza = Eliza()
        response = eliza.respond("I need my coffee")
        assert "your coffee" in response

    def test_respond_handles_percent_in_user_input(self):
        eliza = Eliza()
        response = eliza.respond("I need 100% focus")
        assert "100% focus" in response

    def test_respond_cleans_trailing_punctuation(self):
        eliza = Eliza()
        with patch("elizabot.eliza.random.choice", side_effect=lambda choices: choices[0]):
            assert eliza.respond("I need help?") == "Why do you need help?"
            assert eliza.respond("My dog ran away?") == "I see, your dog ran away."

    def test_respond_quit(self):
        eliza = Eliza()
        response = eliza.respond("quit")
        assert response in {
            "Thank you for talking with me.",
            "Good-bye.",
            "Thank you, that will be $150.  Have a good day!",
        }

    def test_respond_fallback_and_empty(self):
        eliza = Eliza()
        assert isinstance(eliza.respond("something completely unrelated"), str)
        assert eliza.respond("")


class TestElizaBotCommands:
    def _plugin_module(self, testbot):
        plugin = testbot.bot.plugin_manager.plugins["ElizaBot"]
        return plugin, sys.modules[plugin.__class__.__module__]

    def test_plugin_loads_and_shows_in_status(self, testbot):
        testbot.push_message("!status plugins")
        assert "ElizaBot" in testbot.pop_message()

    def test_eliza_greeting(self, testbot):
        testbot.push_message("!eliza Hello")
        assert re.search(r"Hi|Hello", testbot.pop_message())

    def test_eliza_conversation(self, testbot):
        testbot.push_message("!eliza I need a break")
        assert "a break" in testbot.pop_message()

        testbot.push_message("!eliza My mother is great")
        response = testbot.pop_message()
        assert "your mother is great" in response or "mother" in response

        testbot.push_message("!eliza quit")
        farewell = testbot.pop_message()
        assert farewell in {
            "Thank you for talking with me.",
            "Good-bye.",
            "Thank you, that will be $150.  Have a good day!",
        }

    def test_eliza_empty_input(self, testbot):
        testbot.push_message("!eliza")
        assert testbot.pop_message()

    def test_askus_returns_topic(self, testbot):
        _, mod = self._plugin_module(testbot)
        payload = b'{"text": "What is your favorite book?"}'
        with patch.object(mod, "urlopen", return_value=_mock_urlopen_response(payload)) as mock_open:
            testbot.push_message("!askus")
            response = testbot.pop_message()

        mock_open.assert_called_once()
        assert "What is your favorite book?" in response

    def test_askus_network_error(self, testbot):
        _, mod = self._plugin_module(testbot)
        with patch.object(mod, "urlopen", side_effect=URLError("offline")):
            testbot.push_message("!askus")
            response = testbot.pop_message()

        assert "Failed to fetch topic" in response

    def test_complete_empty_args(self, testbot):
        testbot.push_message("!complete")
        assert "Complete what ?" in testbot.pop_message()

    def test_complete_returns_suggestion(self, testbot):
        _, mod = self._plugin_module(testbot)
        xml_payload = (
            b'<?xml version="1.0"?>'
            b"<toplevel>"
            b'<CompleteSuggestion><suggestion data="paris is burning"/></CompleteSuggestion>'
            b'<CompleteSuggestion><suggestion data="paris is in france"/></CompleteSuggestion>'
            b"</toplevel>"
        )
        with patch.object(mod, "urlopen", return_value=_mock_urlopen_response(xml_payload)) as mock_open:
            testbot.push_message("!complete paris is")
            response = testbot.pop_message()

        mock_open.assert_called_once()
        called_url = mock_open.call_args[0][0]
        assert "q=paris%20is" in called_url
        assert response in {"paris is burning", "paris is in france"}

    def test_complete_no_suggestions(self, testbot):
        _, mod = self._plugin_module(testbot)
        xml_payload = b'<?xml version="1.0"?><toplevel/>'
        with patch.object(mod, "urlopen", return_value=_mock_urlopen_response(xml_payload)):
            testbot.push_message("!complete zzzzznotfound")
            response = testbot.pop_message()

        assert "Hmmm... no answer for that" in response

    def test_complete_network_error(self, testbot):
        _, mod = self._plugin_module(testbot)
        with patch.object(mod, "urlopen", side_effect=URLError("offline")):
            testbot.push_message("!complete paris is")
            response = testbot.pop_message()

        assert "Failed to fetch completions" in response

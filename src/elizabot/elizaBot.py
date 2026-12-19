import json
from random import choice
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import urlopen

from errbot import BotPlugin, botcmd
from lxml import objectify

try:
    from .eliza import Eliza
except ImportError:
    from eliza import Eliza


class ElizaBot(BotPlugin):
    eliza_daemon = Eliza()

    @botcmd
    def eliza(self, msg, args):
        """El'cheapo shrink for you."""
        return self.eliza_daemon.respond(args.strip())

    @botcmd
    def askus(self, msg, args):
        """Give us a fun topic to talk about (thanks to http://chatoms.com/)."""
        url = "http://chatoms.com/chatom.json?Normal=1&Fun=2&Philosophy=3&Out+There=4&Love=5&Personal=7"
        try:
            with urlopen(url, timeout=10) as response:
                content = response.read()
        except (URLError, OSError) as exc:
            return f"Failed to fetch topic: {exc}"
        return json.loads(content.decode("utf-8"))["text"]

    @botcmd
    def complete(self, msg, args):
        """Complete the given sentence (thanks to Google autocomplete)."""
        args = args.strip()
        if not args:
            return "Complete what ?"

        url = f"https://google.com/complete/search?q={quote(args)}&output=toolbar"
        try:
            with urlopen(url, timeout=10) as response:
                content = response.read()
        except (URLError, OSError) as exc:
            return f"Failed to fetch completions: {exc}"

        xml = objectify.fromstring(content)
        possibilities = xml.xpath("//toplevel/CompleteSuggestion/suggestion/@data")
        if possibilities:
            return choice(possibilities)
        return "Hmmm... no answer for that"

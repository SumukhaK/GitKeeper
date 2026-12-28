"""OpenCode's engine with a fake in place of the program it starts."""

from unittest.mock import patch

from gitkeeper.relay import engines, opencode


class ArgvEngine(opencode.OpenCodeEngine):
    """Hands each command the engine builds to `runner`, so tests see what OpenCode would get."""

    def __init__(self, runner):
        self.runner = runner

    def run(self, request, on_step=None):
        with patch.object(opencode, "run_opencode", self.runner):
            return super().run(request, on_step)


class OtherEngine:
    """A second engine, called Sarvam Code, that gives the results it was made with."""

    name = "sarvam-code"
    label = "Sarvam Code"
    extra_limit_patterns = ("credits are used up",)

    def __init__(self, *results):
        self.results = list(results)
        self.requests = []

    def prepare(self, request):
        pass

    def run(self, request, on_step=None):
        self.requests.append(request)
        return self.results.pop(0)

    def register(self, monkeypatch):
        monkeypatch.setitem(engines.REGISTRY, self.name, lambda: self)
        return self

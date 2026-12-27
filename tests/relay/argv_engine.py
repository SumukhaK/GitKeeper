"""OpenCode's engine with a fake in place of the program it starts."""

from unittest.mock import patch

from gitkeeper.relay import opencode


class ArgvEngine(opencode.OpenCodeEngine):
    """Hands each command the engine builds to `runner`, so tests see what OpenCode would get."""

    def __init__(self, runner):
        self.runner = runner

    def run(self, request, on_step=None):
        with patch.object(opencode, "run_opencode", self.runner):
            return super().run(request, on_step)

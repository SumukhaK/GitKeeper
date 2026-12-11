"""Fail when a QML-facing view-model slot can block the UI thread.

QML calls ``@Slot`` methods on the UI thread. A direct subprocess or GitHub
call reachable from one of those slots freezes the window. This check walks the
call graph reachable from slots and reports blocking calls unless the method
also runs through ``threading.Thread`` (a thread target, or a lambda passed as
the target and the methods it calls).

Standard library only. Run with no arguments in CI; pass paths to scan others.
"""

from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass
from pathlib import Path

DEFAULT_ROOTS = ("src/gitkeeper/ui/viewmodels",)
BLOCKING_SUBPROCESS = {"run", "call", "check_call", "check_output", "Popen"}
BLOCKING_SELF_CALLABLES = {"_connection_check", "_run_command", "_sign_out"}
BLOCKING_NAMES = {"urlopen"}


@dataclass(frozen=True)
class Problem:
    path: str
    line: int
    method: str
    target: str

    def __str__(self) -> str:
        return (
            f"{self.path}:{self.line}: {self.method} calls {self.target} on the UI thread; "
            "run it in a worker (threading.Thread) and apply the result through a signal."
        )


def _self_attribute(node: ast.AST) -> str | None:
    """The first attribute on ``self`` in an attribute chain, if any."""
    current = node
    while isinstance(current, ast.Attribute):
        if isinstance(current.value, ast.Name) and current.value.id == "self":
            return current.attr
        current = current.value
    return None


def _name_root(node: ast.AST) -> str | None:
    current = node
    while isinstance(current, ast.Attribute):
        current = current.value
    return current.id if isinstance(current, ast.Name) else None


def _blocking_target(node: ast.AST) -> str | None:
    """The dotted name when ``node`` is a blocking call, else ``None``."""
    if isinstance(node, ast.Name) and node.id in BLOCKING_NAMES:
        return node.id
    if isinstance(node, ast.Attribute):
        root = _name_root(node)
        if root == "subprocess" and node.attr in BLOCKING_SUBPROCESS:
            return f"subprocess.{node.attr}"
        if _self_attribute(node) == "_github":
            return "self._github"
    owner = _self_attribute(node)
    if owner in BLOCKING_SELF_CALLABLES:
        return f"self.{owner}"
    return None


def _called_method(node: ast.AST) -> str | None:
    """A method name called as ``self.x()`` or ``x()`` inside a view model."""
    if (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "self"
    ):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return None


class _MethodScan(ast.NodeVisitor):
    """Calls and blocking targets in one method, ignoring nested scopes."""

    def __init__(self) -> None:
        self.calls: set[str] = set()
        self.blocking: list[tuple[int, str]] = []

    def visit_Call(self, node: ast.Call) -> None:
        target = _blocking_target(node.func)
        if target is not None:
            self.blocking.append((node.lineno, target))
        called = _called_method(node.func)
        if called is not None:
            self.calls.add(called)
        self.generic_visit(node)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        # Lambdas are usually worker bodies; the thread-target scan handles them.
        return

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        return

    visit_AsyncFunctionDef = visit_FunctionDef


def _is_slot(node: ast.FunctionDef) -> bool:
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        name = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")
        if name == "Slot":
            return True
    return False


def _is_thread(node: ast.AST) -> bool:
    return _name_root(node) == "threading" and getattr(node, "attr", "") == "Thread"


def _collect_calls(node: ast.AST) -> set[str]:
    calls: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            called = _called_method(child.func)
            if called is not None:
                calls.add(called)
    return calls


def _target_calls(node: ast.AST) -> set[str]:
    if isinstance(node, ast.Lambda):
        return _collect_calls(node)
    called = _called_method(node)
    return {called} if called is not None else set()


def _thread_roots(tree: ast.Module) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not _is_thread(func):
            continue
        for keyword in node.keywords:
            if keyword.arg == "target":
                roots |= _target_calls(keyword.value)
    return roots


def _closure(roots: set[str], calls: dict[str, set[str]]) -> set[str]:
    seen = set(roots)
    stack = list(roots)
    while stack:
        for callee in calls.get(stack.pop(), ()):
            if callee not in seen:
                seen.add(callee)
                stack.append(callee)
    return seen


def scan_source(path: str, source: str) -> list[Problem]:
    tree = ast.parse(source, filename=path)
    problems: list[Problem] = []
    worker_roots = _thread_roots(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        methods: dict[str, _MethodScan] = {}
        slots: set[str] = set()
        for item in node.body:
            if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            scanner = _MethodScan()
            for statement in item.body:
                scanner.visit(statement)
            methods[item.name] = scanner
            if _is_slot(item):
                slots.add(item.name)
        calls = {name: scanner.calls for name, scanner in methods.items()}
        slot_reachable = _closure(slots, calls)
        worker_reachable = _closure(worker_roots, calls)
        for name in sorted(slot_reachable - worker_reachable):
            scanner = methods.get(name)
            if scanner is None:
                continue
            for line, target in scanner.blocking:
                problems.append(Problem(path, line, name, target))
    return problems


def scan(paths: list[str]) -> list[Problem]:
    problems: list[Problem] = []
    for root in paths:
        base = Path(root)
        files = sorted(base.rglob("*.py")) if base.is_dir() else [base]
        for file in files:
            problems.extend(scan_source(str(file), file.read_text(encoding="utf-8")))
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="*", default=list(DEFAULT_ROOTS))
    args = parser.parse_args(argv)
    problems = scan(args.paths)
    for problem in problems:
        print(f"::error::{problem}")
    if not problems:
        print("UI thread guard passed.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

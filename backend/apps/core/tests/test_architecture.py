"""Structural guards for the modular class-based backend architecture."""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

from django.test import SimpleTestCase
from django.utils.module_loading import import_string

from apps.core.views.not_found_view import NotFoundView
from apps.core.views.server_error_view import ServerErrorView

APPS_DIR = Path(__file__).resolve().parents[2]


def _view_modules():
    for path in sorted(APPS_DIR.glob("*/views/*.py")):
        if path.name != "__init__.py":
            yield path


def _serializer_modules():
    for app in APPS_DIR.iterdir():
        serializer_dir = app / "serializers"
        if not serializer_dir.is_dir():
            continue
        for path in sorted(serializer_dir.glob("*.py")):
            if path.name not in {"__init__.py", "payload_builders.py"}:
                yield path


def _top_level_definitions(path: Path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    functions = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    return classes, functions


class ViewStructureTests(SimpleTestCase):
    def test_each_view_module_has_one_class_and_no_functions(self):
        modules = list(_view_modules())
        self.assertTrue(modules)
        for path in modules:
            with self.subTest(module=str(path.relative_to(APPS_DIR))):
                classes, functions = _top_level_definitions(path)
                self.assertEqual(len(classes), 1, f"{path} must define exactly one class")
                self.assertEqual(functions, [], f"{path} must not define function-based views")

    def test_trips_url_callbacks_are_class_based(self):
        from apps.trips.urls import urlpatterns

        self.assertTrue(urlpatterns)
        for pattern in urlpatterns:
            with self.subTest(pattern=pattern.name):
                self.assertTrue(
                    hasattr(pattern.callback, "view_class"),
                    f"{pattern.name} is not backed by a class-based view",
                )

    def test_project_error_handlers_are_class_based_callables(self):
        from config import urls as root_urls

        handler_404 = import_string(root_urls.handler404)
        handler_500 = import_string(root_urls.handler500)
        for handler in (handler_404, handler_500):
            self.assertTrue(callable(handler))
            self.assertFalse(inspect.isfunction(handler))
        self.assertIsInstance(handler_404, NotFoundView)
        self.assertIsInstance(handler_500, ServerErrorView)


class SerializerStructureTests(SimpleTestCase):
    def test_each_serializer_module_has_one_class_and_no_functions(self):
        modules = list(_serializer_modules())
        self.assertTrue(modules)
        for path in modules:
            with self.subTest(module=str(path.relative_to(APPS_DIR))):
                classes, functions = _top_level_definitions(path)
                self.assertEqual(len(classes), 1, f"{path} must define exactly one class")
                self.assertEqual(functions, [], f"{path} must not define helper functions")

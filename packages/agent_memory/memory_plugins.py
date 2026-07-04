from __future__ import annotations

import importlib
import inspect
import logging
import os
from typing import Any


def _is_enabled(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def _find_goodmem_plugin_class() -> type[Any] | None:
    candidates = [
        ("goodmem_adk", "GoodmemPlugin"),
        ("goodmem_adk", "GoodMemPlugin"),
        ("goodmem.plugin", "GoodmemPlugin"),
        ("goodmem.plugin", "GoodMemPlugin"),
        ("goodmem", "GoodmemPlugin"),
        ("goodmem", "GoodMemPlugin"),
    ]
    for module_name, class_name in candidates:
        try:
            module = importlib.import_module(module_name)
            plugin_class = getattr(module, class_name, None)
            if plugin_class is not None:
                return plugin_class
        except Exception:  # noqa: BLE001
            continue
    return None


def _build_kwargs(plugin_class: type[Any]) -> dict[str, Any]:
    api_key = os.getenv("GOODMEM_API_KEY", "").strip()
    space_id = os.getenv("GOODMEM_SPACE_ID", "").strip()
    top_k_raw = os.getenv("GOODMEM_TOP_K", "5").strip()
    try:
        top_k = int(top_k_raw)
    except ValueError:
        top_k = 5

    base_kwargs: dict[str, Any] = {
        "api_key": api_key,
        "space_id": space_id,
        "top_k": top_k,
    }

    signature = inspect.signature(plugin_class)
    accepted = set(signature.parameters.keys())
    return {k: v for k, v in base_kwargs.items() if k in accepted and v not in {"", None}}


def build_memory_plugins() -> list[Any]:
    if not _is_enabled(os.getenv("GOODMEM_ENABLED")):
        return []

    plugin_class = _find_goodmem_plugin_class()
    if plugin_class is None:
        logging.warning(
            "GOODMEM_ENABLED=true but Goodmem plugin package is not installed. "
            "Install plugin package and restart."
        )
        return []

    kwargs = _build_kwargs(plugin_class)
    try:
        plugin = plugin_class(**kwargs)
        return [plugin]
    except Exception as exc:  # noqa: BLE001
        logging.warning("Failed to initialize Goodmem plugin: %s", exc)
        return []

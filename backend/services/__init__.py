"""Business operations shared by the HTTP API and agent tools.

The domain modules are loaded on first attribute access (PEP 562), so importing this
package does not load the models. PyInstaller's ``collect_submodules`` imports packages
without ``django.setup()``, and an eager import here would fail there. The ``legacy_*``
modules are never exposed: the transfer window imports ``tkinter``.
"""

import importlib

SERVICE_API_VERSION = 1

_DOMAINS = (
    "taxes",
    "customers",
    "companies",
    "products",
    "quotes",
    "sales_orders",
    "delivery_notes",
    "invoices",
    "dashboard",
    "print_templates",
)

__all__ = ("SERVICE_API_VERSION", *_DOMAINS)


def __getattr__(name):
    if name in _DOMAINS:
        return importlib.import_module(f"{__name__}.{name}")
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__():
    return sorted({*globals(), *__all__})

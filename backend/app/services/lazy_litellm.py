"""LiteLLM, imported when it is first used.

The import takes over a second and its packages fill about half of the hosted demo's bundle, although neither the
demo nor private mode calls it. Use `from app.services.lazy_litellm import litellm` in place of `import litellm`.
"""
import importlib
import sys


class _NeverRaised(Exception):
    """Stands for a LiteLLM error while LiteLLM is not loaded: it cannot have raised anything."""


class _LiteLLM:
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if "litellm" not in sys.modules and (name.endswith("Error") or name == "Timeout"):
            return _NeverRaised
        module = importlib.import_module("litellm")
        module.drop_params = True
        return getattr(module, name)

    def __setattr__(self, name, value):
        setattr(importlib.import_module("litellm"), name, value)


litellm = _LiteLLM()

"""
owrap - workspace-aware AI assistant orchestration.
"""

__all__ = ["Manager"]


def __getattr__(name):
    if name == "Manager":
        from .dispatch.manager import Manager
        return Manager
    raise AttributeError(name)

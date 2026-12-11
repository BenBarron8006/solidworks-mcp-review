"""Decorator for long tool methods: run them with ISldWorks.CommandInProgress on (see
SolidWorksAutomation.fast_com), which makes out-of-process API calls many times faster."""
import functools


def fast_call(fn):
    @functools.wraps(fn)
    def wrapper(self, *args, **kwargs):
        cm = getattr(self, "fast_com", None)
        if cm is None or getattr(self, "_sw_app", None) is None:
            return fn(self, *args, **kwargs)
        with cm():
            return fn(self, *args, **kwargs)
    return wrapper

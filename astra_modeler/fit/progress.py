# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional progress callback, set in the isolated worker only."""

from contextlib import contextmanager

_callback = None


def publish(fraction, label):
    if _callback is not None:
        _callback(max(0.0, min(1.0, float(fraction))), str(label))


@contextmanager
def reporting(callback):
    global _callback
    saved = _callback
    _callback = callback
    try:
        yield
    finally:
        _callback = saved


@contextmanager
def interval(start, end, phase):
    notify = _callback
    if notify is None:
        yield
    else:
        with reporting(lambda f, message: notify(start + f * (end - start), phase + " · " + message)):
            yield

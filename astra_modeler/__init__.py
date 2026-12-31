# SPDX-License-Identifier: GPL-3.0-or-later
def _modules():
    from . import i18n
    from .atelier import ui
    from .atelier.workflows import panel

    return i18n, panel, ui


def register():
    active = []
    try:
        for module in _modules():
            module.register()
            active.append(module)
    except Exception:
        for module in reversed(active):
            module.unregister()
        raise


def unregister():
    for module in reversed(_modules()):
        module.unregister()

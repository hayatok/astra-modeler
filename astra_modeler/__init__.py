# SPDX-License-Identifier: GPL-3.0-or-later
def _modules():
    from . import i18n, ui, workspace_ui
    from .character import ui as character_ui
    from .fit import ui as fit_ui
    from .studio import ui as studio_ui
    from .surface import ui as surface_ui

    return i18n, ui, workspace_ui, character_ui, surface_ui, studio_ui, fit_ui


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

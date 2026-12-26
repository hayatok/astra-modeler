# SPDX-License-Identifier: GPL-3.0-or-later
def register():
    from . import ui, workspace_ui
    from .character import ui as character_ui
    from .fit import ui as fit_ui
    from .studio import ui as studio_ui
    from .surface import ui as surface_ui

    ui.register()
    try:
        workspace_ui.register()
        try:
            character_ui.register()
            try:
                surface_ui.register()
                try:
                    studio_ui.register()
                    try:
                        fit_ui.register()
                    except Exception:
                        studio_ui.unregister()
                        raise
                except Exception:
                    surface_ui.unregister()
                    raise
            except Exception:
                character_ui.unregister()
                raise
        except Exception:
            workspace_ui.unregister()
            raise
    except Exception:
        ui.unregister()
        raise


def unregister():
    from . import ui, workspace_ui
    from .character import ui as character_ui
    from .fit import ui as fit_ui
    from .studio import ui as studio_ui
    from .surface import ui as surface_ui

    fit_ui.unregister()
    studio_ui.unregister()
    surface_ui.unregister()
    character_ui.unregister()
    workspace_ui.unregister()
    ui.unregister()

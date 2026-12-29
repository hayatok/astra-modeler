# SPDX-License-Identifier: GPL-3.0-or-later


import uuid
from pathlib import Path

import bpy
from bpy.props import (
    StringProperty,
)


def blend_path(**kwargs):
    """Support // paths on both sides of Blender's file-path property change."""
    options = kwargs.pop("options", {"ANIMATABLE"})
    if "is_path_supports_blend_relative" in bpy.types.StringProperty.bl_rna.properties:
        options = options | {"PATH_SUPPORTS_BLEND_RELATIVE"}
    return StringProperty(options=options, **kwargs)


def path_field(layout, settings, key):
    """Keep the field name readable next to Blender's file chooser button."""
    line = layout.column(align=True)
    line.use_property_split = True
    line.use_property_decorate = False
    line.prop(settings, key)


def choices(keys):
    return [(k, k.capitalize(), "") for k in keys]


def new_folder(s, name):
    folder = bpy.path.abspath(s.folder) if s.folder else ""
    if not bpy.data.is_saved and (s.folder.startswith("//") or not folder):
        folder = str(Path(bpy.app.tempdir) / "AstraViews")
    if not folder:
        raise ValueError("Set an output directory.")
    return Path(folder).resolve() / (name + "-" + uuid.uuid4().hex[:10])

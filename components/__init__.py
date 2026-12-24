"""Motion component library. Importing this package registers every component.

Add a component: create a class in any module here, decorate it with
`@register("name", "alias")`, subclass `Component`, implement `prepare()` / `draw()`,
then import the module below. It becomes available to edit plans immediately.
"""
from components.base import REGISTRY, Component, RenderContext, catalog, create, register  # noqa: F401
from components import (  # noqa: F401  (registration side effects)
    text,
    captions,
    hud,
    grid,
    glow,
    arrows,
    highlights,
    cards,
    counters,
    particles,
    screen,
    engineering,
    scene,
    ui,
    showcase,
    hyperframes_clip,
    blender_clip,
)
from components import zoom, transitions  # noqa: F401  (camera + transition functions, not overlays)

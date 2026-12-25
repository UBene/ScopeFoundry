from .presentation import Presentation, resolve_presentation
from .mdi import MdiPresentation
from .detached import DetachedPresentation
from .docked import DockedPresentation
from .presentation_host import PresentationHost


def create_presentation(app, presentation):
    """Compose one Presentation for a BaseMicroscopeApp."""
    selected = Presentation.resolve(presentation)
    if selected == Presentation.MDI:
        return MdiPresentation(app)
    if selected == Presentation.DETACHED:
        return DetachedPresentation(app)
    return DockedPresentation(app)


__all__ = [
    "Presentation",
    "resolve_presentation",
    "MdiPresentation",
    "DetachedPresentation",
    "DockedPresentation",
    "PresentationHost",
    "create_presentation",
]

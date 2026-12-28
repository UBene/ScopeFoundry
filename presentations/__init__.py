from .presentation import Presentation, resolve_presentation
from .mdi import MdiPresentation, MdiPresentationShell
from .detached import DetachedPresentation
from .docked import DockedPresentation
from .presentation_host import PresentationHost
from .presentation_shell import PresentationShell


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
    "PresentationShell",
    "MdiPresentationShell",
    "create_presentation",
]

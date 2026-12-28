import weakref

from qtpy import QtWidgets


_presenters_by_owner = weakref.WeakKeyDictionary()


class WidgetViewPresenter:
    """Owns dynamic widget presenters for one created Qt view."""

    def __init__(self, owner, root_widget, delete_root=False):
        self.owner = owner
        self.root_widget = root_widget
        self.delete_root = delete_root
        self.presenters = []
        self._cleaned = False
        if root_widget is not None:
            try:
                root_widget.destroyed.connect(self._on_root_destroyed)
            except (AttributeError, RuntimeError, TypeError):
                pass

    def _on_root_destroyed(self, *_args) -> None:
        self.cleanup(delete_root=False)

    def add(self, presenter) -> None:
        self.presenters.append(presenter)

    def cleanup(self, delete_root=None) -> None:
        if self._cleaned:
            return
        self._cleaned = True
        for presenter in list(self.presenters):
            presenter.cleanup()
        self.presenters.clear()

        should_delete_root = self.delete_root if delete_root is None else delete_root
        if should_delete_root and getattr(self.root_widget, "deleteLater", None) is not None:
            self.root_widget.deleteLater()


def register_widget_view(owner, root_widget, presenters, delete_root=False) -> WidgetViewPresenter:
    presenter = WidgetViewPresenter(owner, root_widget, delete_root)
    for item in presenters:
        presenter.add(item)

    if root_widget is not None and hasattr(root_widget, "_scopefoundry_widget_presenter"):
        existing = root_widget._scopefoundry_widget_presenter
        if existing._cleaned:
            root_widget._scopefoundry_widget_presenter = presenter
        else:
            existing.presenters.extend(presenter.presenters)
            presenter = existing
    elif root_widget is not None:
        root_widget._scopefoundry_widget_presenter = presenter

    if hasattr(owner, "__weakref__"):
        views = _presenters_by_owner.setdefault(owner, [])
        if presenter not in views:
            views.append(presenter)
    return presenter


def cleanup_widget_views(owner) -> None:
    if not hasattr(owner, "__weakref__"):
        return
    for presenter in list(_presenters_by_owner.pop(owner, [])):
        presenter.cleanup()


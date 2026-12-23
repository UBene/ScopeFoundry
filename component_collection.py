from collections.abc import MutableMapping


class ComponentCollection(MutableMapping):
    """Ordered collection of live hardware or measurement components.

    The live backing store is a regular dict. An internal ordered name list
    preserves slots during reload, and tombstones identify those unavailable
    slots without being exposed through the mapping.
    """

    def __init__(self):
        self._components = {}
        self._order = []
        self._tombstones = set()

    def add(self, name, component):
        if component is None:
            raise TypeError("ComponentCollection values cannot be None")
        if name not in self._components and name not in self._tombstones:
            self._order.append(name)
        self._components[name] = component
        self._tombstones.discard(name)
        self.__dict__[name] = component
        return component

    def tombstone(self, name):
        if name not in self._components:
            raise KeyError(name)
        self._components.pop(name)
        self._tombstones.add(name)
        if name in self.__dict__:
            del self.__dict__[name]

    def restore(self, name, component):
        if component is None:
            raise TypeError("ComponentCollection values cannot be None")
        self._components[name] = component
        self._tombstones.discard(name)
        if name not in self._order:
            self._order.append(name)
        self.__dict__[name] = component
        return component

    def __delitem__(self, name):
        if name not in self._components:
            raise KeyError(name)
        del self._components[name]
        self._tombstones.discard(name)
        if name in self._order:
            self._order.remove(name)
        if name in self.__dict__:
            del self.__dict__[name]

    def __getitem__(self, key):
        return self._components[key]

    def __setitem__(self, key, component):
        if component is None:
            raise TypeError("ComponentCollection values cannot be None")
        self._components[key] = component
        self._tombstones.discard(key)
        if key not in self._order:
            self._order.append(key)
        self.__dict__[key] = component

    def __iter__(self):
        return (name for name in self._order if name in self._components)

    def __len__(self):
        return len(self._components)

    def keys(self):
        return self._live_dict().keys()

    def values(self):
        return self._live_dict().values()

    def items(self):
        return self._live_dict().items()

    def __contains__(self, key):
        return key in self._components

    def _live_dict(self):
        return {
            name: self._components[name]
            for name in self._order
            if name in self._components
        }

    def copy(self):
        copied = ComponentCollection()
        for name, component in self.items():
            copied.add(name, component)
        return copied

    def clear(self):
        self._components.clear()
        self._order.clear()
        self._tombstones.clear()
        for name in list(self.__dict__):
            if name not in {"_components", "_order", "_tombstones"}:
                delattr(self, name)

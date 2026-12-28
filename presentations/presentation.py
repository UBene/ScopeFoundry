import enum


class Presentation(str, enum.Enum):
    MDI = "mdi"
    DETACHED = "detached"
    DOCKED = "docked"

    @classmethod
    def resolve(cls, value) -> "Presentation":
        if isinstance(value, cls):
            return value
        try:
            return cls(str(value).strip().lower())
        except (TypeError, ValueError) as error:
            choices = ", ".join(presentation.value for presentation in cls)
            raise ValueError(
                f"Unknown presentation {value!r}; expected one of: {choices}"
            ) from error


def resolve_presentation(
    presentation=None,
    class_presentation=Presentation.MDI,
) -> Presentation:
    if presentation is not None:
        return Presentation.resolve(presentation)
    return Presentation.resolve(class_presentation)

from collections.abc import Callable

Progress = Callable[[float], None]
"""Called with the share of a step that is finished, from 0 to 1.

Only report a share that was counted, such as frames read. A step that cannot count its work reports
nothing, and the page then shows that it is running without a percentage."""


def ignore(_: float) -> None:
    pass

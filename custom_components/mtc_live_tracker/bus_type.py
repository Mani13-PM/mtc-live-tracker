"""MTC's service types, in the colours Reclaim's map uses.

This module does not depend on Home Assistant.
"""

from enum import Enum


class BusType(Enum):
    """A service type, with its name and colour."""

    ORDINARY = ("Ordinary", "#d9468f")
    LOW_FLOOR = ("Low floor", "#6b3fc2")
    DELUXE = ("Deluxe", "#e8772e")
    EXPRESS = ("Express", "#d4b106")
    SMALL = ("Small bus", "#5f6b7a")
    LADIES = ("Ladies only", "#f490b8")
    ELECTRIC = ("Electric", "#1f9d55")
    ELECTRIC_AC = ("Electric AC", "#1f9d55")
    PREMIUM = ("Premium", "#a8823a")

    def __init__(self, label: str, colour: str) -> None:
        """Name the two parts."""
        self.label = label
        self.colour = colour


def find_bus_type(
    service: str, *, electric: bool, ac: bool, low_floor: bool | None
) -> BusType | None:
    """Return the one type to show, as a bus can have several.

    Without its position, a low floor bus cannot be told from an ordinary one.
    """
    if "Premium" in service:
        return BusType.PREMIUM
    if electric:
        return BusType.ELECTRIC_AC if ac else BusType.ELECTRIC
    if "Small bus" in service:
        return BusType.SMALL
    if "Ladies only" in service:
        return BusType.LADIES
    if low_floor:
        return BusType.LOW_FLOOR
    if "Deluxe" in service:
        return BusType.DELUXE
    if "Express" in service:
        return BusType.EXPRESS
    return None if low_floor is None else BusType.ORDINARY

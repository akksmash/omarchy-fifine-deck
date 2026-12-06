"""Supported devices, as data.

The Fifine AmpliGame D6 is one of a family of HID decks that all speak the same
"CRT" command protocol (Mirabox Stream Dock, Ajazz, and the various
"HOTSPOTEKUSB HID DEMO" clones). For those, adding support is a table entry
rather than code: the wire protocol is identical and only the geometry differs.

A genuinely different deck (Elgato, for instance) speaks a different protocol
and needs a new driver module in deck/drivers/ — but everything above the wire
(config, rendering, the editor, key actions) is already device-agnostic, so a
driver only has to implement the Driver interface in deck/drivers/__init__.py.

ADDING A DEVICE
---------------
Plug it in and run `deck-status --probe`. If it reports a vendor interface with
usage page 0xff__, it is very likely a member of this family: add a Profile
below with its VID/PID and grid, and try `deck-icons --dry-run`. Please send a
pull request with what you find, including whether it worked.
"""
from __future__ import annotations

from dataclasses import dataclass, fields, replace


@dataclass(frozen=True)
class ScreenGeometry:
    width: int | None = None
    height: int | None = None
    content_width: int | None = None
    content_height: int | None = None
    x: int | None = None
    y: int | None = None
    pressable: bool | None = None

    def merge(self, override):
        return replace(self, **{
            field.name: getattr(override, field.name)
            for field in fields(self)
            if getattr(override, field.name) is not None
        })

    def resolve(self, tile):
        width = tile if self.width is None else self.width
        height = tile if self.height is None else self.height
        geometry = replace(
            self,
            width=width,
            height=height,
            content_width=(
                width if self.content_width is None
                else self.content_width
            ),
            content_height=(
                height if self.content_height is None
                else self.content_height
            ),
            x=0 if self.x is None else self.x,
            y=0 if self.y is None else self.y,
            pressable=(
                True if self.pressable is None
                else self.pressable
            ),
        )
        if (
            min(geometry.width, geometry.height,
                geometry.content_width, geometry.content_height) <= 0
            or geometry.x < 0
            or geometry.y < 0
            or geometry.x + geometry.content_width > geometry.width
            or geometry.y + geometry.content_height > geometry.height
        ):
            raise ValueError(f"Invalid screen geometry: {geometry}")
        return geometry



class Profile:
    """Everything that differs between decks of the same protocol family."""

    def __init__(self, *, name, vendor_id, product_id, driver="crt",
                 cols=5, rows=3, tile=85, packet=512, image="JPEG",
                 rotate=180, flip_rows=True, max_tile_bytes=2300,
                 brightness=100, tested=False, notes="",
                 screen_map=None, live_updates=False,
                 geometry=None, screen_overrides=None,
                 requires_priming=True,
                 requires_key_activation=True,
                 requires_attach_settle=True):
        self.name = name
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.driver = driver
        self.cols = cols
        self.rows = rows
        self.tile = tile
        self.packet = packet
        self.image = image
        self.rotate = rotate
        self.flip_rows = flip_rows
        self.max_tile_bytes = max_tile_bytes
        self.brightness = brightness
        self.tested = tested
        self.notes = notes
        self.screen_map = (
            tuple(screen_map) if screen_map is not None else None
        )
        if self.screen_map is not None and (
            len(self.screen_map) != self.keys
            or set(self.screen_map) != set(self.key_range)
        ):
            raise ValueError("screen_map must permute the physical key IDs")
        self.live_updates = live_updates
        self.requires_priming = requires_priming
        self.requires_key_activation = requires_key_activation
        self.requires_attach_settle = requires_attach_settle
        self.geometry = geometry or ScreenGeometry()
        self.screen_overrides = dict(screen_overrides or {})
        for key in self.screen_range:
            if not 1 <= key <= 255:
                raise ValueError(f"Invalid screen ID: {key}")
            self.screen_geometry(key)

    @property
    def screen_range(self):
        return tuple(sorted(
            set(self.key_range) | set(self.screen_overrides)
        ))

    def screen_geometry(self, key):
        override = self.screen_overrides.get(key)
        geometry = self.geometry
        if override is not None:
            geometry = geometry.merge(override)
        return geometry.resolve(self.tile)


    @property
    def keys(self) -> int:
        return self.cols * self.rows

    @property
    def key_range(self):
        return range(1, self.keys + 1)

    def screen_index(self, key: int) -> int:
        """Map a key index to the screen index that sits under it.

        Key events are numbered in reading order (top-left = 1). On this family
        the panel is mounted inverted, so the screens are numbered bottom-up
        (bottom-left = 1). Without the flip every icon lands one row away from
        the key that triggers it.
        """
        if key < 1:
            raise ValueError(f"Unknown screen: {key}")
        if key > self.keys:
            if key in self.screen_overrides:
                return key
            raise ValueError(f"Unknown screen: {key}")
        if self.screen_map is not None:
            return self.screen_map[key - 1]
        if not self.flip_rows:
            return key
        row, col = divmod(key - 1, self.cols)
        return (self.rows - 1 - row) * self.cols + col + 1

    def key_for_screen(self, screen: int) -> int:
        """Inverse of screen_index(). The row flip is its own inverse."""
        if screen < 1:
            raise ValueError(f"Unknown screen: {screen}")
        if screen > self.keys:
            if screen in self.screen_overrides:
                return screen
            raise ValueError(f"Unknown screen: {screen}")
        if self.screen_map is not None:
            return self.screen_map.index(screen) + 1
        return self.screen_index(screen)

    def __repr__(self):
        return (f"<Profile {self.name} {self.vendor_id:04x}:{self.product_id:04x} "
                f"{self.cols}x{self.rows}>")


DEVICES = [
    Profile(
        name="Fifine AmpliGame D6",
        vendor_id=0x3142, product_id=0x0060,
        cols=5, rows=3, tile=85, packet=512, image="JPEG",
        tested=True,
        notes="Reverse-engineered by photographing the panel; product string "
              "'HOTSPOTEKUSB HID DEMO'. The reference device for this project.",
    ),
    # Community-reported sibling. opendeck-ampgd6 targets this PID, so the
    # hardware exists, but nobody has run THIS code against one. Same family,
    # so the geometry below is the D6's and may need adjusting.
    Profile(
        name="Fifine AmpliGame D6 (rev 0007)",
        vendor_id=0x3142, product_id=0x0007,
        cols=5, rows=3, tile=85, packet=512, image="JPEG",
        tested=False,
        notes="UNTESTED. Reported by opendeck-ampgd6 as a different revision. "
              "If you own one, please report whether this profile works.",
    ),
    Profile(
        name="Anko Shortcut Dock",
        vendor_id=0x0100, product_id=0x1008,
        cols=5, rows=3, tile=126, packet=1024,
        rotate=270, flip_rows=False,
        live_updates=True,
        requires_priming=False,
        requires_key_activation=False,
        requires_attach_settle=False,
        screen_map=(
            13, 10, 7, 4, 1,
            14, 11, 8, 5, 2,
            15, 12, 9, 6, 3,
        ),
        geometry=ScreenGeometry(
            content_width=100,
            content_height=100,
            x=26, y=4,
        ),
        screen_overrides={
            16: ScreenGeometry(
                width=112, height=456,
                content_width=56,
                content_height=376,
                x=40, y=40,
                pressable=False,
            ),
        },
        tested=True,
        notes="Live updates and auxiliary display. "
              "Firmware reports only one held button at a time.",
    ),
]


def find_profile(vendor_id: int, product_id: int) -> Profile | None:
    for p in DEVICES:
        if p.vendor_id == vendor_id and p.product_id == product_id:
            return p
    return None


def default_profile() -> Profile:
    return DEVICES[0]

import os
import re

from enum import Enum

from pyrusgeom.vector_2d import Vector2D


class Role(Enum):
    GOALIE = 'Goalie'
    CENTER_BACK = 'CenterBack'
    SIDE_BACK = 'SideBack'
    DEFENSIVE_HALF = 'DefensiveHalf'
    OFFENSIVE_HALF = 'OffensiveHalf'
    SIDE_FORWARD = 'SideForward'
    CENTER_FORWARD = 'CenterForward'
    UNKNOWN = 'Unknown'


_ROLE_MAP = {}
_HOME_MAP = {}
_LINE_RE = re.compile(r'^\s*(\d+)\s+(\S+)\s+(-?[\d.]+)\s+(-?[\d.]+)')


def _load():
    base = 'base' if 'base' in os.listdir('.') else '.'
    path = os.path.join(base, 'formation_dt', 'before_kick_off.conf')
    if not os.path.exists(path):
        return
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            m = _LINE_RE.match(line)
            if not m:
                continue
            unum = int(m.group(1))
            role_name = m.group(2)
            try:
                role = Role(role_name)
            except ValueError:
                role = Role.UNKNOWN
            _ROLE_MAP[unum] = role
            _HOME_MAP[unum] = Vector2D(float(m.group(3)), float(m.group(4)))


_load()


class PlayerRole:
    @staticmethod
    def role(unum: int) -> Role:
        return _ROLE_MAP.get(unum, Role.UNKNOWN)

    @staticmethod
    def home(unum: int) -> Vector2D:
        home = _HOME_MAP.get(unum)
        return home.copy() if home is not None else Vector2D(0.0, 0.0)

    @staticmethod
    def is_attacker(unum: int) -> bool:
        return PlayerRole.role(unum) in (
            Role.OFFENSIVE_HALF,
            Role.SIDE_FORWARD,
            Role.CENTER_FORWARD,
        )

    @staticmethod
    def is_defender(unum: int) -> bool:
        return PlayerRole.role(unum) in (Role.CENTER_BACK, Role.SIDE_BACK, Role.DEFENSIVE_HALF)

    @staticmethod
    def support_point(wm, unum: int) -> Vector2D:
        from base.role_profile import RoleProfile
        return RoleProfile.target(wm, unum)


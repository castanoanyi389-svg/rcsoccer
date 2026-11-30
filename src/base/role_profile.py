from dataclasses import dataclass

from pyrusgeom.vector_2d import Vector2D

from base.player_role import PlayerRole, Role
from lib.rcsc.server_param import ServerParam


@dataclass(frozen=True)
class ZoneProfile:
    role: Role
    x_min: float
    x_max: float
    y_min: float
    y_max: float
    lane_abs_min: float = 0.0
    lane_abs_max: float = 32.0


_PROFILES = {
    Role.GOALIE: ZoneProfile(Role.GOALIE, -52.0, -42.0, -10.0, 10.0),
    Role.CENTER_BACK: ZoneProfile(Role.CENTER_BACK, -50.0, -2.0, -20.0, 20.0),
    Role.SIDE_BACK: ZoneProfile(Role.SIDE_BACK, -50.0, 2.0, -30.0, 30.0, 11.0, 28.0),
    Role.DEFENSIVE_HALF: ZoneProfile(Role.DEFENSIVE_HALF, -42.0, 12.0, -22.0, 22.0),
    Role.OFFENSIVE_HALF: ZoneProfile(Role.OFFENSIVE_HALF, -28.0, 30.0, -25.0, 25.0),
    Role.SIDE_FORWARD: ZoneProfile(Role.SIDE_FORWARD, -18.0, 49.0, -30.0, 30.0, 12.0, 28.0),
    Role.CENTER_FORWARD: ZoneProfile(Role.CENTER_FORWARD, -12.0, 49.0, -14.0, 14.0),
    Role.UNKNOWN: ZoneProfile(Role.UNKNOWN, -50.0, 49.0, -30.0, 30.0),
}


class RoleProfile:
    @staticmethod
    def effective_role(unum: int) -> Role:
        role = PlayerRole.role(unum)
        home = PlayerRole.home(unum)
        if role is Role.CENTER_BACK and abs(home.y()) > 7.0:
            return Role.SIDE_BACK
        return role

    @staticmethod
    def side(unum: int) -> float:
        return 1.0 if PlayerRole.home(unum).y() >= 0.0 else -1.0

    @staticmethod
    def ball_point(wm) -> Vector2D:
        ball = wm.ball()
        if ball.pos_valid():
            return ball.pos()
        seen = ball.seen_pos()
        if seen.is_valid() and ball.seen_pos_count() < 20:
            return seen
        heard = ball.heard_pos()
        if heard.is_valid() and ball.heard_pos_count() < 10:
            return heard
        return ball.pos()

    @staticmethod
    def in_goal_mouth(wm) -> bool:
        ball = RoleProfile.ball_point(wm)
        if not ball.is_valid():
            return False
        sp = ServerParam.i()
        return ball.x() > sp.pitch_half_length() - 12.0 and ball.abs_y() < sp.goal_half_width() + 5.0

    @staticmethod
    def profile(unum: int) -> ZoneProfile:
        return _PROFILES[RoleProfile.effective_role(unum)]

    @staticmethod
    def clamp(point: Vector2D, unum: int) -> Vector2D:
        if not point.is_valid():
            return PlayerRole.home(unum)

        profile = RoleProfile.profile(unum)
        x = max(profile.x_min, min(profile.x_max, point.x()))

        if profile.lane_abs_min > 0.0:
            side = RoleProfile.side(unum)
            low = side * profile.lane_abs_min
            high = side * profile.lane_abs_max
            if low > high:
                low, high = high, low
            y = max(low, min(high, point.y()))
        else:
            y = max(profile.y_min, min(profile.y_max, point.y()))

        return Vector2D(x, y)

    @staticmethod
    def target(wm, unum: int) -> Vector2D:
        sp = ServerParam.i()
        role = RoleProfile.effective_role(unum)
        home = PlayerRole.home(unum)
        ball = RoleProfile.ball_point(wm)

        if role is Role.GOALIE:
            target = Vector2D(-sp.pitch_half_length() + 1.5, ball.y() * 0.15 if ball.is_valid() else 0.0)
            return RoleProfile.clamp(target, unum)

        if not ball.is_valid():
            return RoleProfile.clamp(home, unum)

        attackers = (Role.OFFENSIVE_HALF, Role.SIDE_FORWARD, Role.CENTER_FORWARD)
        if role in attackers and RoleProfile.in_goal_mouth(wm):
            target_x = min(sp.pitch_half_length() + 1.0, ball.x())
            target_y = max(-sp.goal_half_width() - 2.0, min(sp.goal_half_width() + 2.0, ball.y()))
            return Vector2D(target_x, target_y)

        if role is Role.CENTER_BACK:
            target_x = min(-6.0, ball.x() - 20.0)
            target_y = home.y() * 0.6 + ball.y() * 0.2
        elif role is Role.SIDE_BACK:
            side = RoleProfile.side(unum)
            target_x = min(2.0, ball.x() - 14.0)
            target_y = side * max(12.0, min(27.0, abs(home.y()) * 0.7 + abs(ball.y()) * 0.25))
        elif role is Role.DEFENSIVE_HALF:
            target_x = min(12.0, ball.x() - 8.0)
            target_y = home.y() * 0.55 + ball.y() * 0.3
        elif role is Role.OFFENSIVE_HALF:
            target_x = max(home.x(), min(30.0, ball.x() + 6.0))
            target_y = home.y() * 0.6 + ball.y() * 0.35
        elif role is Role.SIDE_FORWARD:
            side = RoleProfile.side(unum)
            target_x = max(home.x(), min(49.0, ball.x() + 8.0))
            target_y = side * max(13.0, min(28.0, abs(home.y()) * 0.8 + abs(ball.y()) * 0.3))
        elif role is Role.CENTER_FORWARD:
            target_x = max(home.x(), min(49.0, ball.x() + 10.0))
            target_y = max(-12.0, min(12.0, home.y() * 0.4 + ball.y() * 0.5))
        else:
            target_x = ball.x()
            target_y = home.y() * 0.5 + ball.y() * 0.5

        target = Vector2D(target_x, target_y)
        target = RoleProfile.clamp(target, unum)

        if role in attackers and ball.x() < sp.pitch_half_length() - 20.0:
            reliable_opponent = any(opp is not None and opp.unum() > 0 and not opp.is_ghost()
                                    and opp.pos_count() <= 10 for opp in wm.opponents())
            if reliable_opponent:
                target = Vector2D(min(target.x(), wm.offside_line_x() - 1.0), target.y())

        return RoleProfile.clamp(target, unum)

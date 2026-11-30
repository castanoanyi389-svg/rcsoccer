from pyrusgeom.vector_2d import Vector2D

from base.player_role import PlayerRole, Role
from base.role_profile import RoleProfile
from lib.action.go_to_point import GoToPoint
from lib.action.neck_turn_to_ball_or_scan import NeckTurnToBallOrScan
from lib.debug.debug import log

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from lib.player.player_agent import PlayerAgent
    from lib.player.world_model import WorldModel


class RoleBehavior:
    @staticmethod
    def adjusted_target(wm: 'WorldModel', unum: int) -> Vector2D:
        role = RoleProfile.effective_role(unum)
        if role is Role.GOALIE:
            return Vector2D.invalid()

        target = RoleProfile.target(wm, unum)

        memory = wm.messenger_memory()
        if (memory.pass_time() == wm.time()
                and len(memory.pass_()) > 0
                and memory.pass_()[0]._receiver == unum
                and memory.pass_()[0]._pos.is_valid()):
            target = memory.pass_()[0]._pos.copy()

        if not target.is_valid():
            return target

        attackers = (Role.OFFENSIVE_HALF, Role.SIDE_FORWARD, Role.CENTER_FORWARD)
        ball = RoleProfile.ball_point(wm)
        near_ball = ball.is_valid() and target.dist(ball) < 7.0
        separation = 1.2 if near_ball else (3.5 if role in attackers else 3.0)
        separation_offset = 0.0

        for tm in wm.teammates():
            if (tm is None or tm.unum() == unum or tm.goalie() or not tm.pos_valid()
                    or tm.pos_count() > 3 or tm.is_ghost()):
                continue
            dist = target.dist(tm.pos())
            if dist < separation:
                side = 1.0 if target.y() >= tm.pos().y() else -1.0
                separation_offset += side * (separation - dist)

        separation_offset = max(-1.5, min(1.5, separation_offset))
        target = target + Vector2D(0.0, separation_offset)

        if role in attackers and RoleProfile.in_goal_mouth(wm):
            return target

        return RoleProfile.clamp(target, unum)

    @staticmethod
    def execute(agent: 'PlayerAgent', dash_power: float, recovery: bool = False) -> bool:
        wm = agent.world()
        unum = wm.self().unum()

        if PlayerRole.role(unum) is Role.GOALIE:
            return False

        target = RoleBehavior.adjusted_target(wm, unum)
        if not target.is_valid():
            return False

        log.debug_client().set_target(target)
        log.debug_client().add_message('role position')
        dist_thr = 1.8 if recovery else 0.9
        cycle = 10 if recovery else 6
        if GoToPoint(target, dist_thr, dash_power, -1.0, cycle, True, 18.0).execute(agent):
            agent.set_neck_action(NeckTurnToBallOrScan())
            return True

        return False

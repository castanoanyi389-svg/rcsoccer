from pyrusgeom.vector_2d import Vector2D

from base.basic_tackle import BasicTackle
from base.bhv_block import Bhv_Block
from base.player_role import PlayerRole
from base.role_behavior import RoleBehavior
from base.role_profile import RoleProfile
from base.stamina_manager import get_normal_dash_power
from base.strategy_formation import StrategyFormation
from lib.action.go_to_point import GoToPoint
from lib.action.intercept import Intercept
from lib.action.neck_turn_to_ball import NeckTurnToBall
from lib.action.neck_turn_to_ball_or_scan import NeckTurnToBallOrScan
from lib.debug.debug import log
from lib.rcsc.server_param import ServerParam

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from lib.player.player_agent import PlayerAgent
    from lib.player.world_model import WorldModel


class BhvMove:
    def __init__(self):
        self._in_recovery_mode = False

    def execute(self, agent: 'PlayerAgent'):
        wm: 'WorldModel' = agent.world()
        unum = wm.self().unum()

        if BasicTackle(0.8, 80).execute(agent):
            return True

        self_min = wm.intercept_table().self_reach_cycle()
        tm_min = wm.intercept_table().teammate_reach_cycle()
        opp_min = wm.intercept_table().opponent_reach_cycle()
        ball_dist = wm.ball().dist_from_self()
        kicker = wm.kickable_teammate()
        kicker_stable = kicker is not None and wm.ball().pos_count() <= 2
        ball_known = wm.ball().pos_valid()
        closest = self_min + 2 <= tm_min or (self_min <= tm_min + 2 and self_min <= opp_min + 5)
        sp = ServerParam.i()
        ball_pos = RoleProfile.ball_point(wm) if ball_known else Vector2D.invalid()
        sideline_ball = ball_pos.is_valid() and ball_pos.abs_y() >= sp.pitch_half_width() - 2.5

        if (sideline_ball and not wm.self().goalie() and self_min <= 12
                and self_min <= tm_min + 4):
            target = wm.ball().inertia_point(1)
            target = Vector2D(max(-sp.pitch_half_length() + 0.5, min(sp.pitch_half_length() - 0.5, target.x())),
                              max(-sp.pitch_half_width() + 0.5, min(sp.pitch_half_width() - 0.5, target.y())))
            log.debug_client().set_target(target)
            log.debug_client().add_message('sideline ball chase')
            if GoToPoint(target, 0.05, sp.max_dash_power(), -1.0, 2, False, 12.0).execute(agent):
                agent.set_neck_action(NeckTurnToBall())
                return True

        if (not wm.self().goalie() and RoleProfile.in_goal_mouth(wm)
                and wm.self().pos().dist(RoleProfile.ball_point(wm)) < 16.0):
            ball_pos = RoleProfile.ball_point(wm)
            my_dist = wm.self().pos().dist(ball_pos)
            nearest_dist = min((tm.pos().dist(ball_pos) for tm in wm.teammates()
                                if tm is not None and not tm.goalie() and tm.pos_valid()
                                and tm.pos_count() <= 3 and not tm.is_ghost()),
                               default=my_dist)
            if my_dist <= nearest_dist + 2.0:
                target = ball_pos.copy()
                if wm.ball().vel_valid():
                    target = target + wm.ball().vel()
                target = Vector2D(min(sp.pitch_half_length() + 0.8, target.x()),
                                  max(-sp.goal_half_width() - 2.0,
                                      min(sp.goal_half_width() + 2.0, target.y())))
                log.debug_client().set_target(target)
                log.debug_client().add_message('goal mouth chase')
                if GoToPoint(target, 0.05, sp.max_dash_power(), -1.0, 2, False, 12.0).execute(agent):
                    agent.set_neck_action(NeckTurnToBall())
                    return True

        if not kicker_stable and ball_known and ball_dist < 9.0 and closest:
            target = wm.ball().inertia_point(1)
            log.debug_client().set_target(target)
            log.debug_client().add_message('chase ball')
            if GoToPoint(target, 0.05, ServerParam.i().max_dash_power(), -1.0, 2, False, 12.0).execute(agent):
                agent.set_neck_action(NeckTurnToBall())
                return True

        if not kicker_stable and ball_known and self_min <= min(9, tm_min + 3) and self_min <= opp_min + 6:
            log.debug_client().add_message('intercept')
            if Intercept().execute(agent):
                agent.set_neck_action(NeckTurnToBall())
                return True

        if opp_min < min(self_min, tm_min) and opp_min <= 3 and ball_dist < 12.0:
            if Bhv_Block().execute(agent):
                agent.set_neck_action(NeckTurnToBall())
                return True

        if kicker is not None and opp_min <= 5 and self_min < 12:
            my_kicker_dist = wm.self().pos().dist(kicker.pos())
            other_dists = [t.pos().dist(kicker.pos()) for t in wm.teammates()
                           if t is not None and t.unum() > 0
                           and t.unum() not in (unum, kicker.unum())
                           and not t.goalie() and t.pos_valid()]
            if my_kicker_dist <= min(other_dists, default=100.0) + 2.0:
                target = kicker.pos() + (wm.ball().pos() - kicker.pos()) * 0.6
                log.debug_client().set_target(target)
                log.debug_client().add_message('press')
                if GoToPoint(target, 0.4, ServerParam.i().max_dash_power(), -1.0, 3, False, 15.0).execute(agent):
                    agent.set_neck_action(NeckTurnToBall())
                    return True

        if (ball_known and kicker is not None and not wm.self().goalie()
                and ball_dist < 7.0 and self_min <= 6):
            target = self._close_support_target(wm, unum, kicker.pos())
            if target.is_valid():
                log.debug_client().set_target(target)
                log.debug_client().add_message('close support')
                if GoToPoint(target, 0.4, ServerParam.i().max_dash_power(), -1.0, 3, False, 10.0).execute(agent):
                    agent.set_neck_action(NeckTurnToBall())
                    return True

        dash_power, self._in_recovery_mode = get_normal_dash_power(wm, self._in_recovery_mode)
        need_recover = wm.self().stamina() < ServerParam.i().stamina_max() * 0.28

        if RoleBehavior.execute(agent, dash_power, need_recover):
            return True

        target = self._support_target(wm, unum)
        if not target.is_valid():
            target = StrategyFormation().i().get_pos(unum)

        log.debug_client().set_target(target)
        log.debug_client().add_message('recover' if need_recover else 'support')
        dist_thr = 1.5 if need_recover else max(0.7, min(1.8, ball_dist * 0.06))
        cycle = 10 if need_recover else 5
        if GoToPoint(target, dist_thr, dash_power, -1.0, cycle, True, 15.0).execute(agent):
            agent.set_neck_action(NeckTurnToBallOrScan())
            return True

        if wm.ball().vel_valid() and wm.ball().vel().r() > 1.0:
            moving_target = target + wm.ball().vel() * 0.15
            moving_target = Vector2D(max(-50.0, min(50.0, moving_target.x())),
                                     max(-31.0, min(31.0, moving_target.y())))
            if GoToPoint(moving_target, 0.3, dash_power, -1.0, 5, True, 15.0).execute(agent):
                agent.set_neck_action(NeckTurnToBallOrScan())
                return True

        agent.do_turn(0)
        agent.set_neck_action(NeckTurnToBallOrScan())
        return True

    @staticmethod
    def _close_support_target(wm: 'WorldModel', unum: int, anchor: Vector2D):
        sp = ServerParam.i()
        ball = RoleProfile.ball_point(wm)
        home = PlayerRole.home(unum)
        side = RoleProfile.side(unum) if abs(home.y()) >= 1.0 else (1.0 if unum % 2 == 0 else -1.0)
        if ball.x() < 0.0:
            forward = -2.0
        else:
            forward = min(2.0, max(0.0, wm.offside_line_x() - ball.x() - 1.0))
        target = anchor + Vector2D(forward, side * 2.5)
        return Vector2D(max(-sp.pitch_half_length() + 1.0, min(sp.pitch_half_length() - 1.0, target.x())),
                        max(-sp.pitch_half_width() + 1.0, min(sp.pitch_half_width() - 1.0, target.y())))

    def _support_target(self, wm: 'WorldModel', unum: int):
        target = PlayerRole.support_point(wm, unum)
        if not target.is_valid():
            return target

        ball = RoleProfile.ball_point(wm)
        near_ball = ball.is_valid() and target.dist(ball) < 7.0
        separation = 1.2 if near_ball else 3.5
        separation_offset = 0.0

        for tm in wm.teammates():
            if (tm is None or tm.unum() == unum or tm.goalie() or not tm.pos_valid()
                    or tm.pos_count() > 3 or tm.is_ghost()):
                continue
            dist = target.dist(tm.pos())
            if dist < separation:
                side = 1.0 if unum % 2 == 0 else -1.0
                separation_offset += side * (separation - dist)

        separation_offset = max(-1.5, min(1.5, separation_offset))
        target = target + Vector2D(0.0, separation_offset)

        return Vector2D(max(-50.0, min(50.0, target.x())),
                        max(-31.0, min(31.0, target.y())))

from typing import List

from pyrusgeom.vector_2d import Vector2D

from base.generator_action import KickAction, ShootAction
from base.generator_clear import BhvClearGen
from base.generator_dribble import BhvDribbleGen
from base.generator_pass import BhvPassGen
from base.generator_shoot import BhvShhotGen
from base.player_role import Role
from base.role_profile import RoleProfile
from lib.action.go_to_point import GoToPoint
from lib.action.hold_ball import HoldBall
from lib.action.neck_scan_players import NeckScanPlayers
from lib.action.neck_turn_to_ball import NeckTurnToBall
from lib.action.smart_kick import SmartKick
from lib.debug.debug import log
from lib.messenger.pass_messenger import PassMessenger
from lib.rcsc.server_param import ServerParam

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from lib.player.world_model import WorldModel
    from lib.player.player_agent import PlayerAgent


class BhvKick:
    _last_pass_unum = 0
    _last_pass_time = -100

    def __init__(self):
        pass

    def execute(self, agent: 'PlayerAgent'):
        wm: 'WorldModel' = agent.world()
        sp = ServerParam.i()
        ball_pos = wm.ball().pos()

        if not wm.self().is_kickable():
            self._approach_ball(agent, wm)
            return True

        shoot = BhvShhotGen().generator(wm)
        passes: List[KickAction] = BhvPassGen().generator(wm)
        dribbles: List[KickAction] = BhvDribbleGen().generator(wm)

        if BhvKick._last_pass_unum > 0 and wm.time().cycle() - BhvKick._last_pass_time <= 6:
            for candidate in passes:
                if candidate.target_unum == BhvKick._last_pass_unum:
                    candidate.eval -= 8.0

        kicker_role = RoleProfile.effective_role(wm.self().unum())
        if kicker_role in (Role.GOALIE, Role.CENTER_BACK, Role.SIDE_BACK, Role.DEFENSIVE_HALF):
            for candidate in passes:
                receiver_role = RoleProfile.effective_role(candidate.target_unum)
                if receiver_role in (Role.OFFENSIVE_HALF, Role.SIDE_FORWARD, Role.CENTER_FORWARD):
                    candidate.eval += 7.0
                elif receiver_role in (Role.CENTER_BACK, Role.SIDE_BACK):
                    candidate.eval -= 4.0

        if ball_pos.x() > 15.0:
            for candidate in passes:
                if candidate.target_ball_pos.x() < ball_pos.x() - 1.0:
                    candidate.eval -= 30.0 + 4.0 * (ball_pos.x() - candidate.target_ball_pos.x())

        best_pass = max(passes) if passes else None
        best_dribble = max(dribbles) if dribbles else None
        pressure = wm.kickable_opponent() or wm.intercept_table().opponent_reach_cycle() <= 2
        goal_dist = sp.their_team_goal_pos().dist(ball_pos)

        if ball_pos.x() > sp.pitch_half_length() - 15.0 and goal_dist < 30.0:
            forced_target = self._forced_shoot_target(wm, sp) or Vector2D(sp.pitch_half_length(), 0.0)
            forced_shoot = ShootAction(0, forced_target, sp.ball_speed_max(),
                                       (forced_target - ball_pos).th(),
                                       ball_pos.dist(forced_target), 1)
            forced_shoot.score = 1000.0
            forced_shoot.forced = True
            self._execute_shoot(agent, forced_shoot)
            return True

        attack_third = ball_pos.x() > 18.0 and goal_dist < 42.0
        if (attack_third and shoot is not None
                and shoot.target_point.is_valid()
                and self._shoot_lane_clear(wm, shoot.target_point)):
            self._execute_shoot(agent, shoot)
            return True

        if attack_third:
            forced_target = self._forced_shoot_target(wm, sp)
            if forced_target is not None:
                forced_shoot = ShootAction(0, forced_target, sp.ball_speed_max(),
                                           (forced_target - ball_pos).th(),
                                           ball_pos.dist(forced_target), 1)
                forced_shoot.score = 1000.0
                forced_shoot.forced = True
                self._execute_shoot(agent, forced_shoot)
                return True

        advance_dribble = (best_dribble is not None
                           and best_dribble.target_ball_pos.x() > ball_pos.x() + 0.5)
        forward_pass = (best_pass is not None
                        and best_pass.target_ball_pos.x() > ball_pos.x() + 2.0
                        and best_pass.min_opp_dist >= 3.0)

        if shoot is not None and (shoot.score >= 120.0 or (goal_dist < 18.0 and shoot.score >= 70.0)):
            self._execute_shoot(agent, shoot)
            return True

        if pressure and best_pass is not None:
            self._execute_kick(agent, best_pass, 1)
            return True

        if forward_pass:
            self._execute_kick(agent, best_pass, 1)
            return True

        if advance_dribble and not pressure:
            self._execute_kick(agent, best_dribble, 1)
            return True

        if best_pass is not None and (best_dribble is None or best_pass.eval >= best_dribble.eval + 5.0):
            self._execute_kick(agent, best_pass, 1)
            return True

        if best_dribble is not None:
            self._execute_kick(agent, best_dribble, 1)
            return True

        if best_pass is not None:
            self._execute_kick(agent, best_pass, 1)
            return True

        if shoot is not None:
            self._execute_shoot(agent, shoot)
            return True

        return self.no_candidate_action(agent)

    def _execute_shoot(self, agent: 'PlayerAgent', shoot):
        wm = agent.world()
        log.debug_client().set_target(shoot.target_point)
        log.debug_client().add_message('shoot to ' + str(shoot.target_point) + ' ' + str(shoot.first_ball_speed))
        if not SmartKick(shoot.target_point, shoot.first_ball_speed,
                         shoot.first_ball_speed - 1, 3).execute(agent):
            self._approach_ball(agent, wm)
            return False
        agent.set_neck_action(NeckScanPlayers())
        return True

    @staticmethod
    def _forced_shoot_target(wm: 'WorldModel', sp):
        ball_pos = wm.ball().pos()
        targets = [Vector2D(sp.pitch_half_length(), 0.0),
                   Vector2D(sp.pitch_half_length(), sp.goal_half_width() - 1.0),
                   Vector2D(sp.pitch_half_length(), -sp.goal_half_width() + 1.0)]
        for target in targets:
            if BhvKick._shoot_lane_clear(wm, target):
                return target
        return None

    @staticmethod
    def _shoot_lane_clear(wm: 'WorldModel', target: Vector2D):
        ball_pos = wm.ball().pos()
        shot_dir = target - ball_pos
        shot_len2 = shot_dir.r2()
        if shot_len2 < 0.01:
            return False

        for opp in wm.opponents():
            if opp is None or opp.unum() < 1 or opp.pos_count() > 10 or opp.is_ghost():
                continue

            rel = opp.pos() - ball_pos
            projection = (rel.x() * shot_dir.x() + rel.y() * shot_dir.y()) / shot_len2
            if projection < -0.2 or projection > 1.2:
                continue

            projection = max(0.0, min(1.0, projection))
            nearest = ball_pos + shot_dir * projection
            control = 1.2
            ptype = opp.player_type()
            if ptype is not None:
                control = ptype.kickable_area() + 0.3
                if ball_pos.x() > ServerParam.i().pitch_half_length() - 30.0:
                    control = min(control, 1.0)
            if nearest.dist(opp.pos()) < control:
                return False

        return True

    def _execute_kick(self, agent: 'PlayerAgent', best_action: KickAction, speed_delta: float):
        wm = agent.world()
        target = best_action.target_ball_pos
        log.debug_client().set_target(target)
        log.debug_client().add_message(best_action.type.value + ' to ' + str(target) + ' ' + str(best_action.start_ball_speed))
        if not SmartKick(target, best_action.start_ball_speed,
                         best_action.start_ball_speed - speed_delta, 3).execute(agent):
            self._approach_ball(agent, wm)
            return False
        if best_action.type.value == 'Pass':
            BhvKick._last_pass_unum = best_action.target_unum
            BhvKick._last_pass_time = wm.time().cycle()
            play_state = getattr(agent, 'play_state', None)
            if callable(play_state):
                play_state = play_state()
            if play_state is not None and hasattr(play_state, 'set_pass'):
                play_state.set_pass(wm, best_action.target_unum, best_action.target_ball_pos, 12)
            agent.add_say_message(PassMessenger(best_action.target_unum,
                                                 best_action.target_ball_pos,
                                                 agent.effector().queued_next_ball_pos(),
                                                 agent.effector().queued_next_ball_vel()))
        agent.set_neck_action(NeckScanPlayers())
        return True

    def _approach_ball(self, agent: 'PlayerAgent', wm: 'WorldModel'):
        target = wm.ball().inertia_point(1)
        log.debug_client().set_target(target)
        log.debug_client().add_message('approach ball')
        GoToPoint(target, 0.05, ServerParam.i().max_dash_power(), -1.0, 2, False, 12.0).execute(agent)
        agent.set_neck_action(NeckTurnToBall())

    def no_candidate_action(self, agent: 'PlayerAgent'):
        wm = agent.world()
        opp_min = wm.intercept_table().opponent_reach_cycle()
        if opp_min <= 3:
            action_candidates = BhvClearGen().generator(wm)
            if len(action_candidates) > 0:
                best_action: KickAction = max(action_candidates)
                target = best_action.target_ball_pos
                log.debug_client().set_target(target)
                log.debug_client().add_message(best_action.type.value + ' to ' + str(target) + ' ' + str(best_action.start_ball_speed))
                SmartKick(target, best_action.start_ball_speed,
                          best_action.start_ball_speed - 2.0, 2).execute(agent)

        agent.set_neck_action(NeckScanPlayers())
        return HoldBall().execute(agent)

import time
from pyrusgeom.vector_2d import Vector2D

from base.decision import get_decision
from base.play_state import PlayState
from base.sample_communication import SampleCommunication
from base.view_tactical import ViewTactical
from lib.action.go_to_point import GoToPoint
from lib.action.intercept import Intercept
from lib.action.neck_turn_to_ball import NeckTurnToBall
from lib.action.neck_turn_to_point import NeckTurnToPoint
from lib.action.neck_turn_to_ball_or_scan import NeckTurnToBallOrScan
from lib.action.scan_field import ScanField
from lib.debug.debug import log
from lib.debug.level import Level
from lib.player.player_agent import PlayerAgent
from lib.rcsc.server_param import ServerParam


class SamplePlayer(PlayerAgent):
    def __init__(self, goalie=False):
        super().__init__(goalie)

        self._communication = SampleCommunication()
        self._play_state = PlayState()

    def play_state(self) -> PlayState:
        return self._play_state

    def action_impl(self):
        if self.do_preprocess():
            return

        get_decision(self)

    def do_preprocess(self):
        wm = self.world()
        self._play_state.update(wm)

        if wm.self().is_frozen():
            self.set_view_action(ViewTactical())
            self.set_neck_action(NeckTurnToBallOrScan())
            return True

        if not wm.self().pos_valid():
            self.set_view_action(ViewTactical())
            ScanField().execute(self)
            return True

        self.set_view_action(ViewTactical())

        if self.do_heard_pass_receive():
            return True

        if self._ball_needs_search(wm):
            return self._search_ball(wm)

        return False

    def _ball_needs_search(self, wm):
        ball = wm.ball()
        if wm.self().is_kickable() and ball.dist_from_self() < 2.5:
            return False
        if not ball.pos_valid():
            return True
        if ball.ghost_count() >= 6 and ball.seen_pos_count() > 10:
            return True
        if ball.seen_pos_count() == 0 and ball.pos_count() > 20:
            return True
        return False

    def _search_ball(self, wm):
        sp = ServerParam.i()
        ball = wm.ball()
        seen_pos = ball.seen_pos()
        center = seen_pos if seen_pos.is_valid() else ball.pos()
        if not center.is_valid():
            center = ball.heard_pos()

        if not center.is_valid():
            ScanField().execute(self)
            return True

        if ball.vel_valid():
            center = center + ball.vel() * 0.7

        center = Vector2D(max(-sp.pitch_half_length() + 0.5, min(sp.pitch_half_length() - 0.5, center.x())),
                          max(-sp.pitch_half_width() + 0.5, min(sp.pitch_half_width() - 0.5, center.y())))

        log.debug_client().set_target(center)
        log.debug_client().add_message('search ball')
        if wm.self().pos().dist(center) > 1.5:
            if not GoToPoint(center, 0.3, sp.max_dash_power(), -1.0, 4, False, 20.0).execute(self):
                self.do_turn(0)
        self.set_neck_action(NeckTurnToPoint(center))
        return True

    def do_heard_pass_receive(self):
        wm = self.world()

        if wm.messenger_memory().pass_time() != wm.time() \
            or len(wm.messenger_memory().pass_()) == 0 \
            or wm.messenger_memory().pass_()[0]._receiver != wm.self().unum():

            return False

        self_min = wm.intercept_table().self_reach_cycle()
        intercept_pos = wm.ball().inertia_point(self_min)
        heard_pos = wm.messenger_memory().pass_()[0]._pos
        self._play_state.set_pass(wm, wm.self().unum(), heard_pos, 10)

        log.sw_log().team().add_text( f"(sample palyer do heard pass) heard_pos={heard_pos}, intercept_pos={intercept_pos}")

        if not wm.kickable_teammate() \
            and wm.ball().pos_count() <= 1 \
            and wm.ball().vel_count() <= 1 \
            and self_min < 20:
            log.sw_log().team().add_text( f"(sample palyer do heard pass) intercepting!, self_min={self_min}")
            log.debug_client().add_message("Comm:Receive:Intercept")
            Intercept().execute(self)
            self.set_neck_action(NeckTurnToBall())
            return True
        else:
            log.sw_log().team().add_text( f"(sample palyer do heard pass) go to point!, cycle={self_min}")
            log.debug_client().set_target(heard_pos)
            log.debug_client().add_message("Comm:Receive:GoTo")

            GoToPoint(heard_pos, 0.5, ServerParam.i().max_dash_power()).execute(self)
            self.set_neck_action(NeckTurnToBall())
            return True

        # TODO INTENTION?!?

























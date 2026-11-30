from pyrusgeom.vector_2d import Vector2D

from lib.rcsc.types import GameModeType

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from lib.player.world_model import WorldModel


class PlayState:
    BUILD = 'BUILD'
    DEFEND = 'DEFEND'
    TRANSITION = 'TRANSITION'
    ATTACK = 'ATTACK'
    SET_PLAY = 'SET_PLAY'
    PASS = 'PASS'

    def __init__(self):
        self._mode = self.BUILD
        self._play_id = 0
        self._receiver = 0
        self._target = Vector2D.invalid()
        self._deadline = -1
        self._reason = ''

    def mode(self) -> str:
        return self._mode

    def receiver(self) -> int:
        return self._receiver

    def target(self) -> Vector2D:
        return self._target.copy() if self._target.is_valid() else Vector2D.invalid()

    def reason(self) -> str:
        return self._reason

    def is_pass_to(self, unum: int) -> bool:
        return self._mode == self.PASS and self._receiver == unum

    def set_pass(self, wm: 'WorldModel', receiver: int, target: Vector2D, cycles: int = 10) -> None:
        self._mode = self.PASS
        self._play_id += 1
        self._receiver = receiver
        self._target = target.copy() if target.is_valid() else Vector2D.invalid()
        self._deadline = wm.time().cycle() + max(2, cycles)
        self._reason = 'pass'

    def clear_pass(self) -> None:
        self._mode = self.BUILD
        self._receiver = 0
        self._target = Vector2D.invalid()
        self._deadline = -1
        self._reason = ''

    def update(self, wm: 'WorldModel') -> None:
        cycle = wm.time().cycle()
        if self._mode == self.PASS and cycle > self._deadline:
            self.clear_pass()

        if self._mode == self.PASS:
            return

        gm = wm.game_mode().type()
        ball = wm.ball().pos()

        if gm is not GameModeType.PlayOn:
            self._mode = self.SET_PLAY
            self._reason = 'game mode'
            return

        if not ball.is_valid():
            self._mode = self.TRANSITION
            self._reason = 'ball unknown'
            return

        opp_min = wm.intercept_table().opponent_reach_cycle()
        self_min = wm.intercept_table().self_reach_cycle()
        tm_min = wm.intercept_table().teammate_reach_cycle()

        if opp_min <= 2 and opp_min < min(self_min, tm_min):
            self._mode = self.TRANSITION
            self._reason = 'opponent pressure'
        elif ball.x() < -25.0:
            self._mode = self.DEFEND
            self._reason = 'defend third'
        elif ball.x() > 10.0:
            self._mode = self.ATTACK
            self._reason = 'attack third'
        else:
            self._mode = self.BUILD
            self._reason = 'build'

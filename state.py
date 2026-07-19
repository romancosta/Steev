"""state.py — State enum + transition guard (spec §3)."""

import enum
import logging

log = logging.getLogger("steven.state")


class State(enum.Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"


# Legal transitions. Anything else is a bug -> logged + forced reset to IDLE.
_LEGAL = {
    State.IDLE:      {State.LISTENING},
    State.LISTENING: {State.THINKING, State.IDLE},          # IDLE = empty/timeout discard
    State.THINKING:  {State.SPEAKING, State.IDLE},          # IDLE = API failure (after error earcon)
    State.SPEAKING:  {State.IDLE, State.LISTENING},         # LISTENING = barge-in
}


class Machine:
    def __init__(self):
        self.state = State.IDLE

    def to(self, new: "State") -> "State":
        if new not in _LEGAL[self.state]:
            log.error("Illegal transition %s -> %s; forcing IDLE", self.state, new)
            self.state = State.IDLE
            return self.state
        log.info("%s -> %s", self.state.value, new.value)
        self.state = new
        return self.state

    def reset(self):
        if self.state is not State.IDLE:
            log.warning("Reset %s -> idle", self.state.value)
        self.state = State.IDLE

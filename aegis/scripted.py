"""A stand-in for an AI model, so that lessons about agents need no account and always run the same way.

A lesson's test writes scripted("first reply", "second reply") inside "args_py", "init_py" or
"calls_py". The player's code calls it like a model and gets the replies in order.
"""

import copy


class Scripted:
    """Calling it, with anything, gives the next reply.

    A reply that is an error is raised. A reply that is a function is called with what the
    model was sent, so a test can show what arrived.
    """

    def __init__(self, *replies, name="model"):
        self.replies, self.name, self.asked = replies, name, 0

    def __call__(self, *args, **kwargs):
        self.asked += 1
        if self.asked > len(self.replies):
            had = "1 reply" if len(self.replies) == 1 else f"{len(self.replies)} replies"
            raise RuntimeError(f"The {self.name} was called {self.asked} times, but this test only has {had}.")
        reply = self.replies[self.asked - 1]
        if isinstance(reply, Exception):
            raise reply
        return reply(*args, **kwargs) if callable(reply) else copy.deepcopy(reply)

    def __repr__(self):
        return self.name

    # Two copies of a test's inputs have to count as equal, to see if the player changed the rest.
    def __eq__(self, other):
        return isinstance(other, Scripted) and other.name == self.name

    def __hash__(self):
        return hash(self.name)

    def script(self) -> str:
        """The replies in order, for the results panel."""
        lines = [f"{number}. " + (f"raises {reply!r}" if isinstance(reply, Exception)
                                  else "depends on what it's sent" if callable(reply) else repr(reply))
                 for number, reply in enumerate(self.replies[:12], start=1)]
        lines = [line if len(line) <= 300 else line[:297] + "..." for line in lines]
        if len(self.replies) > 12:
            lines.append(f"... {len(self.replies)} replies in total")
        return "\n".join([f"{self.name} replies:", *lines])

"""Scripted LLM test double. NOT a model: replays a fixed script so loop/gate/state logic can be unit-tested offline.
Results produced with it are never reported as LLM evaluation results."""
from typing import Callable


class ScriptedLLM:
    def __init__(self, steps: list):
        """steps: list; each item is a list of events or a callable(convo)->list of events."""
        self.steps, self.i, self.log = list(steps), 0, []

    def start(self, history, user_text):
        return {"history": history, "user": user_text, "tool_results": []}

    async def step(self, convo, system, tools):
        s = self.steps[self.i]
        self.i += 1
        self.log.append(system)
        for ev in (s(convo) if callable(s) else s):
            yield ev
        yield {"type": "usage", "in": 100, "out": 20}

    def add_tool_results(self, convo, results):
        convo["tool_results"].append(results)

import json

class KnowledgeBase:
    def __init__(self):
        self.steps = self._load("data/steps.json")
        self.rules = self._load("data/rules.json")

    def _load(self, path):
        with open(path, "r") as f:
            return json.load(f)

    def is_valid_step(self, step):
        return step in self.steps["step_patterns"]

    def get_rules(self, feature):
        return self.rules.get(feature, {})
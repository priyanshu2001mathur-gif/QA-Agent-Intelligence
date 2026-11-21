class ScenarioValidator:
    def __init__(self, knowledge):
        self.knowledge = knowledge

    def validate(self, scenario_steps):
        invalid = [
            step for step in scenario_steps
            if not self.knowledge.is_valid_step(step)
        ]
        return len(invalid) == 0, invalid
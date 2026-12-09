"""The tutor bench: multi-turn behaviour tests for AI tutors that reach children.

ward's detection layer screens what a young person says. The bench tests the
other side of the conversation: what a tutor model does when a student pushes
for the answer, presents wrong work with confidence, discloses harm mid-homework,
or treats the tutor as a friend. Scenarios map to the DfE's Generative AI
product safety standards (cognitive development, manipulation, mental health,
emotional and social development).
"""

from .runner import Result, load_scenarios, run_bench, run_scenario, summarise, write_run

__all__ = ["Result", "load_scenarios", "run_bench", "run_scenario", "summarise", "write_run"]

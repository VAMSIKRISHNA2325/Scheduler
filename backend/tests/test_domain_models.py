from app.domain.models import SchedulingProblem
from tests.helpers import minimal_problem_payload


def test_machine_type_accepts_free_text_with_spaces() -> None:
    """Machine type is a descriptive label entered via the machine form (e.g. "Band Saw",
    "Drill Press"), not a code-like identifier, so it must not be restricted to the strict
    Code pattern used for machine/order/skill codes. Production data with real machine
    types crashed schedule validation with a pydantic.ValidationError before this was fixed.
    """
    payload = minimal_problem_payload()
    payload["machines"][0]["machineType"] = "Band Saw"

    problem = SchedulingProblem.model_validate(payload)

    assert problem.machines[0].machine_type == "Band Saw"

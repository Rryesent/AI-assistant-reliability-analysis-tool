import pytest

from backend.schemas import Status, Task
from backend.validator import validate_input, verify_result


@pytest.fixture
def weibull():
    return {"beta": 2, "eta": 1000, "t": 500, "unit": "h"}


def test_weibull_inputs(weibull):
    gate = validate_input(Task.WEIBULL, {**weibull, "eta": 60_000, "eta_unit": "min"})
    assert gate.status == Status.OK
    assert gate.params == weibull


def test_missing_eta(weibull):
    del weibull["eta"]
    gate = validate_input(Task.WEIBULL, weibull)
    assert gate.status == Status.NEEDS_INFO
    assert any(check.fields == ["eta"] and check.status == "pending" for check in gate.checks)


@pytest.mark.parametrize(("field", "value"), [
    ("t", -1), ("beta", 0), ("eta", -10), ("eta", 0), ("beta", "2"), ("t", True),
    ("eta", float("nan")), ("t", float("inf")), ("beta", float("-inf")),
    ("unit", "month"), ("eta", 10**400),
])
def test_invalid_weibull(weibull, field, value):
    weibull[field] = value
    assert validate_input(Task.WEIBULL, weibull).status == Status.INVALID


def test_exponential_unit_conversion_and_rate_assumptions():
    params = {"failure_rate": .006, "rate_unit": "min", "t": 1, "unit": "h"}
    gate = validate_input(Task.EXPONENTIAL, params)
    assert gate.status == Status.OK
    assert gate.params["failure_rate"] == pytest.approx(.36)
    assert validate_input(Task.EXPONENTIAL, {**params, "failure_rate": -1}).status == Status.INVALID
    assert validate_input(Task.EXPONENTIAL, {**params, "constant_failure_rate": False}).status == Status.INVALID


@pytest.mark.parametrize("task", [Task.SERIES, Task.PARALLEL])
def test_component_mission_time_and_independence(task):
    params = {"components": [.8, .9], "t": 1, "unit": "h", "same_mission_time": True}
    assert validate_input(task, params).status == Status.NEEDS_INFO
    assert validate_input(task, {**params, "independent": False}).status == Status.INVALID
    gate = validate_input(task, {**params, "independent": True})
    assert gate.status == Status.OK
    assert gate.params["components"] == [.8, .9]
    assert validate_input(task, {**params, "independent": True, "components": [1.1]}).status == Status.INVALID
    params.pop("same_mission_time")
    assert validate_input(task, {**params, "independent": True}).status == Status.NEEDS_INFO
    params.update(independent=True, components=[{"reliability": .8, "t": 60, "unit": "min"}])
    assert validate_input(task, params).status == Status.OK
    params["components"][0]["t"] = 61
    assert validate_input(task, params).status == Status.INVALID


@pytest.mark.parametrize(("r", "f", "curve", "code"), [
    (1.1, -.1, (), "probability_range"),
    (.8, .3, (), "probability_complement"),
    (.8, .2, (), "invalid_curve"),
    (.8, .2, ((0, 1), (100, .7), (500, .8)), "invalid_curve"),
    (.8, .2, ((0, 1), (500, .9)), "invalid_curve"),
    (.8, .2, ((0, 1), (499, .8)), "invalid_curve"),
    (.8, .2, ((0, 1), (500, .8), (501, .7)), "result_verified"),
])
def test_result_verification(weibull, r, f, curve, code):
    assert verify_result(Task.WEIBULL, weibull, r, f, curve).code == code


def test_system_result_bounds():
    params = {"components": [.8, .9], "t": 1}
    assert verify_result(Task.SERIES, params, .95, .05, ()).code == "series_bound"
    assert verify_result(Task.PARALLEL, params, .85, .15, ()).code == "parallel_bound"

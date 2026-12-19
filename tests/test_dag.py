"""Check the Airflow DAG. Airflow only exists inside Docker, so these tests are skipped elsewhere.

Run them in Docker:
    docker compose run --rm airflow-scheduler python -m pytest /opt/project/tests/test_dag.py
"""

import sys
from pathlib import Path

import pytest

# "airflow.sdk", not "airflow": the project's own airflow/ folder would also count as "airflow"
pytest.importorskip("airflow.sdk")

from airflow.dag_processing.dagbag import DagBag  # noqa: E402

DAGS = Path(__file__).parents[1] / "airflow" / "dags"
sys.path.append(str(DAGS))  # so the tests can import the DAG file, as Airflow does


@pytest.fixture(scope="module")
def dag_bag() -> DagBag:
    return DagBag(dag_folder=str(DAGS))


def test_dags_load_without_errors(dag_bag) -> None:
    assert dag_bag.import_errors == {}


def test_steps_run_in_the_right_order(dag_bag) -> None:
    dag = dag_bag.dags["eu_obligations"]
    order = ["ingest", "link_flanders", "parse", "extract", "check_with_llm",
             "find_flemish_obligations", "compare_with_eu", "transform"]  # fmt: skip
    assert sorted(dag.task_ids) == sorted(order)
    for before, after in zip(order, order[1:]):
        assert dag.get_task(before).downstream_task_ids == {after}


def test_failed_steps_are_retried(dag_bag) -> None:
    for task in dag_bag.dags["eu_obligations"].tasks:
        assert task.retries == 2


def test_failure_writes_an_alert(tmp_path, monkeypatch) -> None:
    import eu_obligations

    alerts = tmp_path / "alerts.log"
    monkeypatch.setattr(eu_obligations, "ALERTS", alerts)

    class Task:
        dag_id, task_id, try_number = "eu_obligations", "parse", 3

    context = {"task_instance": Task(), "run_id": "manual_1", "exception": "No such file"}
    eu_obligations.write_alert(context)
    assert "FAILED eu_obligations.parse (run manual_1, try 3): No such file" in alerts.read_text()

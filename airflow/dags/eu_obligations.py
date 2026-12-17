"""The pipeline as an Airflow DAG: ingest -> parse -> extract -> transform, every morning.

Each task runs one step of the project in its own Python environment (/opt/pipeline-venv),
the same way as on the command line: python -m src.<step>.run
"""

from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

PROJECT = "/opt/project"  # the project folder, mounted in docker-compose.yml
PYTHON = "/opt/pipeline-venv/bin/python"
ALERTS = Path(PROJECT) / "data" / "alerts.log"
TIMEZONE = ZoneInfo("Europe/Brussels")  # the containers themselves run on UTC


def write_alert(context: dict) -> None:
    """Called when a task has failed after all its retries: add a line to data/alerts.log."""
    task = context["task_instance"]
    line = (
        f"{datetime.now(TIMEZONE):%Y-%m-%d %H:%M} FAILED {task.dag_id}.{task.task_id} "
        f"(run {context['run_id']}, try {task.try_number}): {context.get('exception')}\n"
    )
    ALERTS.parent.mkdir(parents=True, exist_ok=True)
    with ALERTS.open("a", encoding="utf-8") as file:
        file.write(line)


with DAG(
    dag_id="eu_obligations",
    description="Download EU directives and find their obligations",
    schedule="0 7 * * *",  # every day at 7:00
    start_date=pendulum.datetime(2026, 12, 1, tz=TIMEZONE),
    catchup=False,  # don't run again for days when the laptop was off
    max_active_runs=1,  # two runs at once would write to the same database
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
        "on_failure_callback": write_alert,
    },
    tags=["eu-obligations"],
) as dag:
    steps = [
        ("ingest", "Download new directives and their texts", 30),
        ("parse", "Split the texts into sentences", 10),
        ("extract", "Find obligations with the rules", 10),
        ("transform", "Build and test the tables with dbt", 10),
    ]
    tasks = [
        BashOperator(
            task_id=step,
            doc=description,
            bash_command=f"{PYTHON} -m src.{step}.run",
            cwd=PROJECT,
            execution_timeout=timedelta(minutes=minutes),
        )
        for step, description, minutes in steps
    ]
    for before, after in zip(tasks, tasks[1:]):
        before >> after

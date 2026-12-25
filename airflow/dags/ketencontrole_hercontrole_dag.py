"""Check for confirmed reference updates without rerunning the monthly schedule."""

from airflow.sdk import DAG
from airflow.providers.standard.operators.bash import BashOperator
from airflow.timetables.trigger import CronTriggerTimetable
import pendulum

with DAG(
    dag_id="ketencontrole_hercontrole",
    start_date=pendulum.datetime(2026, 12, 24, tz="Europe/Amsterdam"),
    schedule=CronTriggerTimetable("30 * * * *", timezone="Europe/Amsterdam"),
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=True,
) as dag:
    # Exit 99 means no reviewer has confirmed changes; skip rather than fail.
    recheck = BashOperator(
        task_id="hercontrole",
        bash_command="python3 /opt/airflow/scripts/hercontrole.py",
        skip_on_exit_code=99,
        pool="ketencontrole_pool",
    )

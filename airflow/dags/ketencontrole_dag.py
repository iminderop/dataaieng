from airflow.sdk import DAG
from airflow.providers.standard.operators.bash import BashOperator
from airflow.timetables.trigger import CronTriggerTimetable
import pendulum

with DAG(
    dag_id="ketencontrole",
start_date=pendulum.datetime(2026, 12, 24, tz="Europe/Amsterdam"),
    schedule=CronTriggerTimetable(
        "0 9 16 * *",
        timezone="Europe/Amsterdam"
    ),
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=True,
) as dag:

    # Test the processing logic using synthetic data.
    test_ketencontrole = BashOperator(
        task_id="test_ketencontrole",
        bash_command=(
            "cd /opt/airflow/scripts && "
            "python3 -m unittest -v test_bulkmut"
        )
    )

    # Execute the actual Ketencontrole workflow.
    run_ketencontrole = BashOperator(
        task_id="run_ketencontrole",
        bash_command="python3 /opt/airflow/scripts/run_bulkmut.py",
        pool="ketencontrole_pool"
    )

    # Only execute the workflow if the tests succeed.
    test_ketencontrole >> run_ketencontrole
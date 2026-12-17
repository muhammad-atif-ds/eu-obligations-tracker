# Airflow, plus a separate Python environment for the pipeline.
# Airflow pins many package versions itself, so the pipeline's packages (pandas, dbt, ...)
# get their own environment to avoid version conflicts.
FROM apache/airflow:3.4.1-python3.13

COPY requirements.txt /tmp/requirements.txt

# The image runs as the user "airflow", who may not write to /opt: make the folder as root first
USER root
RUN mkdir /opt/pipeline-venv && chown airflow:root /opt/pipeline-venv
USER airflow
RUN python -m venv /opt/pipeline-venv \
    && /opt/pipeline-venv/bin/pip install --no-cache-dir -r /tmp/requirements.txt

# Only for the DAG tests, which run inside this image
RUN pip install --no-cache-dir pytest==9.2.0

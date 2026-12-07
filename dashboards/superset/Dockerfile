# Superset 6.1.0 with the DuckDB driver, provisioned with the market-monitor dashboard.
#
# The Python 3.11 variant is required: lake.duckdb is written by duckdb 2.0.0, which ships no
# wheel for Python 3.10 (the default Superset image), and a DuckDB file must be read by the same
# storage version that wrote it.
FROM apache/superset:6.1.0-py311

USER root
RUN . /app/.venv/bin/activate \
    && uv pip install --no-cache duckdb==2.0.0 duckdb-engine==0.17.0

COPY superset_config.py /app/pythonpath/superset_config.py
COPY bootstrap.sh dashboard.py provision.py /app/dashboards/
RUN chmod 0755 /app/dashboards/bootstrap.sh

USER superset
CMD ["/app/dashboards/bootstrap.sh"]

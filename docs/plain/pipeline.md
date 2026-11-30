Technical version: [pipeline/README.md](../../pipeline/README.md)

# The tools that load the data

The pipeline (a sequence of steps that moves data into the database) uses Python (a programming language).

- [airflow_dag.py](../../pipeline/airflow_dag.py) describes the loading steps for Apache Airflow (software that coordinates tasks). It takes CSV files (tables saved as text) into Neo4j (the graph database used by this project).
- [neo4j_loader.py](../../pipeline/neo4j_loader.py) provides the Python tools for connecting to Neo4j and sending database requests.
- [requirements.txt](../../pipeline/requirements.txt) lists the supporting software packages to install.

The technical guide explains installation and connection settings. The tools read the database address, user name and password from environment variables (settings supplied to a running program).

[Plain-English index](README.md)

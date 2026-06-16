"""
Healthcare Data Warehouse ETL package.

Modules
-------
extract   : Download / load the source CSV(s).
transform : Clean and reshape source data into star-schema-friendly DataFrames.
validate  : Data-quality checks run during the load.
load      : Bulk-load DataFrames into PostgreSQL.
main      : Orchestrator that wires the above together.
"""

__version__ = "1.0.0"

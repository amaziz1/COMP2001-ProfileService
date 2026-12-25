
"""
ProfileService database connection.

Connects to the existing COMP2001 coursework database.
Does not create, modify or delete database objects.
"""

import os

from sqlalchemy import create_engine
from sqlalchemy.engine import URL


def create_database_engine():
    """
    Create a SQLAlchemy connection to the existing SQL Server database.
    Database credentials are obtained from environment variables.
    """

    required_variables = [
        "DB_SERVER",
        "DB_NAME",
        "DB_USER",
        "DB_PASSWORD"
    ]

    missing = [
        variable
        for variable in required_variables
        if not os.getenv(variable)
    ]

    if missing:
        raise RuntimeError(
            "Missing database environment variables: "
            + ", ".join(missing)
        )

    connection_url = URL.create(
        drivername="mssql+pyodbc",
        username=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        host=os.environ["DB_SERVER"],
        database=os.environ["DB_NAME"],
        query={
            "driver": "ODBC Driver 18 for SQL Server",
            "Encrypt": "yes",
            "TrustServerCertificate": "yes"
        }
    )

    engine = create_engine(
        connection_url,
        pool_pre_ping=True,
        pool_recycle=1800
    )

    return engine


# Shared database engine for ProfileService
engine = create_database_engine()

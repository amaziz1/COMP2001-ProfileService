
# config.py

import os
import pathlib
import connexion
from urllib.parse import quote_plus

from flask_sqlalchemy import SQLAlchemy
from flask_marshmallow import Marshmallow

basedir = pathlib.Path(__file__).parent.resolve()

connex_app = connexion.App(
    __name__,
    specification_dir=basedir
)

app = connex_app.app

# SQL Server connection details from environment variables
server = os.environ["DB_SERVER"]
database = os.environ["DB_NAME"]
username = os.environ["DB_USER"]
password = os.environ["DB_PASSWORD"]

driver = "{ODBC Driver 18 for SQL Server}"

odbc_connection = (
    f"DRIVER={driver};"
    f"SERVER={server};"
    f"DATABASE={database};"
    f"UID={username};"
    f"PWD={password};"
    "Encrypt=yes;"
    "TrustServerCertificate=yes;"
    "Connection Timeout=30;"
    "Trusted_Connection=no;"
)

connection_uri = (
    "mssql+pyodbc:///?odbc_connect="
    + quote_plus(odbc_connection)
)

app.config["SQLALCHEMY_DATABASE_URI"] = connection_uri
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
ma = Marshmallow(app)

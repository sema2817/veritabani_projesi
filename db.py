import os
from dotenv import load_dotenv
import psycopg

load_dotenv()

def get_connection():
    database_url = os.getenv("database_url") or os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("database_url bulunamadi")
    return psycopg.connect(database_url)
import psycopg2
import psycopg2.extras
import os
from dotenv import load_dotenv

load_dotenv()

def get_connection():
    try:
        conn = psycopg2.connect(
            host=os.getenv("POSTGRES_HOST"),
            port=os.getenv("POSTGRES_PORT"),
            user=os.getenv("POSTGRES_USER"),
            password=os.getenv("POSTGRES_PASSWORD"),
            database=os.getenv("POSTGRES_DB"),
            sslmode="require",  # Obligatorio para Supabase
            cursor_factory=psycopg2.extras.DictCursor
        )
        return conn
    except Exception as e:
        print("❌ Error conectando a la base de datos")
        print("HOST:", os.getenv("POSTGRES_HOST"))
        raise

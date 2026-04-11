"""Shared database connection module."""
import os
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))

def get_connection():
    url = os.environ.get('DATABASE_URL') or os.environ.get('SUPABASE_URL')
    if not url:
        raise RuntimeError("Set DATABASE_URL or SUPABASE_URL in .env")
    return psycopg2.connect(url)

def get_cursor(conn):
    return conn.cursor(cursor_factory=RealDictCursor)

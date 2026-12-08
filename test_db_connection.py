import os
import psycopg
from dotenv import load_dotenv

load_dotenv()

print("Starting database connection test...")

try:
    with psycopg.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD")
    ) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT current_user, current_database();")
            result = cur.fetchone()

            print("DATABASE CONNECTION SUCCESSFUL!")
            print("User:", result[0])
            print("Database:", result[1])

except Exception as error:
    print("DATABASE CONNECTION FAILED!")
    print("Error:", error)
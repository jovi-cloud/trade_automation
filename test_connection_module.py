
from src.database.connection import get_connection

print("Testing central database connection...")

try:
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT current_user, current_database();"
            )
            user, database = cur.fetchone()

            print("CONNECTION SUCCESSFUL!")
            print("User:", user)
            print("Database:", database)

except Exception as error:
    print("CONNECTION FAILED!")
    print(error)

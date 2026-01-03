# check_database.py
# این اسکریپت محتویات جدول positions را برای عیب‌یابی نمایش می‌دهد.

import sqlite3
from config import DB_NAME

def inspect_db():
    """Connects to the DB and prints all rows from the positions table."""
    print(f"--- Inspecting Database: {DB_NAME} ---")
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()

        print("\n--- Content of 'positions' table: ---")
        cursor.execute("SELECT * FROM positions;")
        rows = cursor.fetchall()

        if not rows:
            print("Table is empty.")
        else:
            # Get column names from the cursor description
            column_names = [description[0] for description in cursor.description]
            print(f"Columns: {column_names}")
            print("-" * 80)
            for row in rows:
                print(row)

        conn.close()
    except sqlite3.Error as e:
        print(f"An error occurred while reading the database: {e}")

if __name__ == "__main__":
    inspect_db()
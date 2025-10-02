import sqlite3
from contextlib import closing

DB_PATH = "conversation_history.db"

def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            role TEXT,
            message TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """)
        conn.commit()
    #print("the function init_db executed")

def save_message(session_id, role, message):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO conversations (session_id, role, message) VALUES (?, ?, ?)",
            (session_id, role, message)
        )
        conn.commit()
    #print("the function save_message executed")

def get_conversation(session_id):
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute(
            "SELECT role, message, timestamp FROM conversations WHERE session_id = ? ORDER BY id",
            (session_id,)
        )
        #print("the function get_conversation executed")
        return cursor.fetchall()


from flask import Flask, request, jsonify
import sqlite3
import os
from flask_cors import CORS
from datetime import datetime

app = Flask(__name__)
# Initialize CORS to allow requests from your React frontend (localhost:5173)
CORS(app) 

# --- CONFIGURATION: Uses a simple file-based database ---
DATABASE_FILE = 'violations.db' 
# --------------------------------------------------------

def get_db_connection():
    """Establishes a connection to the SQLite database file."""
    conn = sqlite3.connect(DATABASE_FILE)
    # Allows us to access columns by name (as a dict) instead of index (as a tuple)
    conn.row_factory = sqlite3.Row 
    return conn

def setup_database():
    """Creates the violations table if it does not exist."""
    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        
        # SQL to create the table (using SQLite syntax)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS violations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                car_number TEXT NOT NULL,
                current_speed_ms REAL NOT NULL,
                allowed_speed_ms REAL NOT NULL,
                violation_margin REAL NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                # Using TEXT for timestamp with default value
                timestamp TEXT DEFAULT CURRENT_TIMESTAMP, 
                status TEXT DEFAULT 'Reported'
            );
        """)
        conn.commit()
        cur.close()
        print("Database setup complete: 'violations.db' created and table ensured.")
        
    except Exception as e:
        print(f"!!! Database setup error: {e} !!!")
    finally:
        if conn:
            conn.close()


@app.route('/api/violation/report', methods=['POST'])
def receive_violation_report():
    """API endpoint to receive speed violation data from the OBU."""
    data = request.get_json()
    conn = None
    
    if not data:
        return jsonify({"message": "No data received"}), 400

    try:
        # Data extraction and validation
        car_number = data['car_number']
        current_speed_ms = float(data['current_speed_ms'])
        allowed_speed_ms = float(data['allowed_speed_ms'])
        lat, lon = map(float, data['current_location'].split(','))
        violation_margin = current_speed_ms - allowed_speed_ms
        
        conn = get_db_connection()
        cur = conn.cursor()
        
        # Insert into DB (using SQLite '?' placeholders)
        cur.execute("""
            INSERT INTO violations (car_number, current_speed_ms, allowed_speed_ms, violation_margin, latitude, longitude)
            VALUES (?, ?, ?, ?, ?, ?);
        """, (car_number, current_speed_ms, allowed_speed_ms, violation_margin, lat, lon))
        
        violation_id = cur.lastrowid # SQLite way to get the last inserted ID
        conn.commit()
        cur.close()

        print(f"--- SUCCESS: Violation ID {violation_id} recorded for {car_number} ---")
        return jsonify({
            "message": "Violation recorded successfully",
            "violation_id": violation_id
        }), 201

    except Exception as e:
        print(f"Error processing violation: {e}")
        if conn:
            conn.rollback() 
        return jsonify({"message": "Internal server error during processing"}), 500
    
    finally:
        if conn:
            conn.close()

@app.route('/api/violations', methods=['GET'])
def get_all_violations():
    """Fetches all violation records for the CMS dashboard."""
    # This function is what the React frontend calls!
    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        # Order by timestamp in descending order (newest first)
        cur.execute("SELECT * FROM violations ORDER BY timestamp DESC;")
        
        # Convert the SQLite Row objects to a list of dictionaries for JSON
        violations_list = [dict(row) for row in cur.fetchall()]
        
        cur.close()
        return jsonify(violations_list)
        
    except Exception as e:
        # If any error occurs (like the DB file being corrupted), Flask will catch it.
        print(f"Error fetching violations: {e}")
        # The browser console will show this 500 error if this function fails!
        return jsonify({"message": "Failed to fetch data due to server error"}), 500 
    finally:
        if conn:
            conn.close()


if __name__ == '__main__':
    setup_database() # Ensure the table exists before starting the API
    app.run(debug=True)
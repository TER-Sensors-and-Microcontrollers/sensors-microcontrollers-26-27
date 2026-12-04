# app.py
# 
#  hosts the webapp, initializes the SQLite
#  database, and (tentatively) defines several relevant routes

# Importing flask module in the project is mandatory
# An object of Flask class is our WSGI application.
from flask import Flask, render_template, g, jsonify
import sqlite3
from flask_socketio import SocketIO
import threading
from multiprocessing import shared_memory
import time
import atexit
# import serial
#from ER-sensors-microcontrollers.pi.globals import *
import numpy as np
from collections import deque
import os 
from flask import request

# live = {}
# live_lock = threading.Lock()

# def publish(reading):
#     with live_lock:
#         live.setdefault(reading[0], deque(maxlen=1000)).append(reading)

# @app.route('/live/<int:sensor_id>')
# def get_live(sensor_id):
#     since = request.args.get('since', 0, type=float)
#     with live_lock:
#         rows = [r for r in live.get(sensor_id, []) if r[4] > since]
#     return jsonify([{"sensor_id": r[0], "name": r[1], "data": r[2],
#                      "unit": r[3], "timestamp": r[4]} for r in rows])

# Flask constructor takes the name of 
# current module (__name__) as argument.
app = Flask(__name__)
socketio = SocketIO(app)
DATABASE = 'database.db'


"""
HOME SCREEN ROUTE
"""

# The route() function of the Flask class is a decorator, 
# which tells the application which URL should call 
# the associated function.
@app.route('/')
# ‘/’ URL is bound with run() function. 
def display_index():


    # return render_template("index.html", data=data_to_send)
    return render_template("index.html",)
    #cursor.close

    # return render_template("index.html", array_data = shm_data)
    #return render_template("index.html", data = data_to_send)

@app.route('/SD')
def display_SD():
    return render_template("SD.html",)
"""
OTHER ROUTES / ENDPOINTS
"""

# /get_since/<sensor_id>/<last_id>
#
# returns every reading for this sensor with a reading_id greater than last_id,
# oldest first, at most 500 at a time. If last_id is 0 (the graph has nothing yet),
# returns the newest 500 instead, so a fresh graph starts at "now" instead of
@app.route('/get_since/<int:sensor_id>/<int:last_id>')
def get_since(sensor_id, last_id):
    db = get_db()
    cursor = db.cursor()
    if last_id == 0:
        cursor.execute(
            "SELECT * FROM sensor_readings WHERE sensor_id = ? "
            "ORDER BY reading_id DESC LIMIT 500",
            (sensor_id,))
        rows = cursor.fetchall()[::-1]   # flip back to oldest-first
    else:
        cursor.execute(
            "SELECT * FROM sensor_readings WHERE sensor_id = ? AND reading_id > ? "
            "ORDER BY reading_id LIMIT 500",
            (sensor_id, last_id))
        rows = cursor.fetchall()
        cursor.close()
    return jsonify([dict(r) for r in rows])


# /pair/<x_id>/<y_id>
#
# returns the latest 500 (x, y) points for a scatter plot of two sensors.
# For each Y reading, x is the latest X reading recorded at or before it
# (sensors from the same CAN frame line up exactly). Oldest first.
@app.route('/pair/<int:x_id>/<int:y_id>')
def get_pairs(x_id, y_id):
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "SELECT "
        "  (SELECT x.data FROM sensor_readings x "
        "   WHERE x.sensor_id = ? AND x.reading_id <= y.reading_id "
        "   ORDER BY x.reading_id DESC LIMIT 1) AS x, "
        "  y.data AS y "
        "FROM sensor_readings y "
        "WHERE y.sensor_id = ? "
        "ORDER BY y.reading_id DESC LIMIT 500",
        (x_id, y_id))
    rows = cursor.fetchall()
    cursor.close()
    points = [{"x": r["x"], "y": r["y"]} for r in reversed(rows) if r["x"] is not None]
    return jsonify(points)

# /readings
# Grab entire db of sensor readings
@app.route('/readings')
def list_users():
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM sensor_readings")
    readings = cursor.fetchall()
    cursor.close()
    return str([dict(r) for r in readings]) # Example output

# /get_test/<sensor_id>
# given id of test sensor where:
# 
# 1 = motor_temp
# 2 = battery
# 3 = pressure
# 
# returns JSON response of most recently saved reading of this id.
# JSON payload is as follows:
#  {
#     "reading_id": int,
#     "sensor_id": int,
#     "name": str,
#     "data": float/real,
#     "timestamp": datetime
#  }

@app.route('/get_all_data/<sensor_id>')
def get_all_data_db(sensor_id:int):
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT * FROM sensor_readings " \
    "WHERE sensor_id = ?", (sensor_id,))
    row = cursor.fetchall()
    cursor.close()

    if not row:
        return jsonify({"error": "No sensor data found for id " + sensor_id}), 404

    readings = []
    for r in row:
        reading = {
            "reading_id": r[0],
            "sensor_id": r[1],
            "name": r[2],
            "data": r[3],
            "unit": r[4],
            "timestamp": r[5]
        }
        readings.append(reading)

    return jsonify(readings)

# /get_dp/<sensor_id>
# given id of sensor, returns most recent reading of that id


@app.route('/get_dp/<sensor_id>')
def get_datapoint(sensor_id:int):
    db = get_db()
    cursor = db.cursor()
    # '?' character in the cursor query uses the value passed in from get_datapoint
    # otherwise using sensor_id = sensor_id would query for itself
   
    cursor.execute(
        "SELECT * FROM sensor_readings "
        "WHERE sensor_id = ?"
        "ORDER BY timestamp DESC LIMIT 1",
        (sensor_id,)
    )
    rows = cursor.fetchall()
    cursor.close()

    # return error if the query does not return any results
    if not rows:
        return jsonify({"error": "No up-to-date sensor data found for id " + sensor_id}), 404
    
    # turn reading into JSON object
    reading = {
        "reading_id": rows[0][0],
        "sensor_id": rows[0][1],
        "name": rows[0][2],
        "data": rows[0][3],
        "unit": rows[0][4],
        "timestamp": rows[0][5]
    }

    return jsonify(reading)

# /unique_sensors
# 
# returns JSON response of all unique sensor id,name,unit tuples ordered by id, ascending
# 404 if no sensors found in db

@app.route('/unique_sensors')
def get_unique_sensors():
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT DISTINCT sensor_id,name,unit FROM sensor_readings ORDER BY sensor_id")
    rows = cursor.fetchall()

    if not rows:
        return jsonify({"error": "No sensor data found"}), 404
    
    cursor.close()

    return [dict(r) for r in rows]

# /faults
# 
# returns JSON response of all faults found in the Motor Controller
# based on latest database results of ids 1710 -> 1713
@app.route('/faults')
def get_faults():
    errors = []
    db = get_db()
    cursor = db.cursor()
    # Post faults low bits (2 Bytes)
    cursor.execute(
        "SELECT * FROM sensor_readings "
        "WHERE sensor_id = 1710 "
        "ORDER BY timestamp DESC LIMIT 1",
    )
    row = cursor.fetchall()
    if not row:                          # no fault data yet: return what we have
        cursor.close()
        return jsonify(errors)
    bits = int(row[0][3]).to_bytes(2, 'little')
    if (bits[0] >> 0 & 1):
        errors.append({"type": "post", "error": "HW de-saturation fault"})
    if (bits[0] >> 1 & 1):
        errors.append({"type": "post", "error": "HW Over-current fault"})
    if (bits[0] >> 2 & 1):
        errors.append({"type": "post", "error": "Accelerator Shorted"})
    if (bits[0] >> 3 & 1):
        errors.append({"type": "post", "error": "Accelerator Open"})
    if (bits[0] >> 4 & 1):
        errors.append({"type": "post", "error": "Current Sensor Low"})
    if (bits[0] >> 5 & 1):
        errors.append({"type": "post", "error": "Current Sensor High"})
    if (bits[0] >> 6 & 1):
        errors.append({"type": "post", "error": "Module Temperature Low"})
    if (bits[0] >> 7 & 1):
        errors.append({"type": "post", "error": "Module Temperature High"})
    
    if (bits[1] >> 0 & 1):
        errors.append({"type": "post", "error": "Control PCB Temperature Low"})
    if (bits[1] >> 1 & 1):
        errors.append({"type": "post", "error": "Control PCB Temperature High"})
    if (bits[1] >> 2 & 1):
        errors.append({"type": "post", "error": "Gate Drive PCB Temperature Low"})
    if (bits[1] >> 3 & 1):
        errors.append({"type": "post", "error": "Gate Drive PCB Temperature High"})
    if (bits[1] >> 4 & 1):
        errors.append({"type": "post", "error": "5V Sense Voltage Low"})
    if (bits[1] >> 5 & 1):
        errors.append({"type": "post", "error": "5V Sense Voltage High"})
    if (bits[1] >> 6 & 1):
        errors.append({"type": "post", "error": "12V Sense Voltage Low"})
    if (bits[1] >> 7 & 1):
        errors.append({"type": "post", "error": "12V Sense Voltage High"})
    # Post faults high bits (2 Bytes)
    cursor.execute(
        "SELECT * FROM sensor_readings "
        "WHERE sensor_id = 1711 "
        "ORDER BY timestamp DESC LIMIT 1"
    )
    row = cursor.fetchall()
    if not row:                          # no fault data yet: return what we have
        cursor.close()
        return jsonify(errors)
    bits = int(row[0][3]).to_bytes(2, 'little')
    if (bits[0] >> 0 & 1):
        errors.append({"type": "post", "error": "2.5V Sense Voltage Low"})
    if (bits[0] >> 1 & 1):
        errors.append({"type": "post", "error": "2.5V Sense Voltage High"})
    if (bits[0] >> 2 & 1):
        errors.append({"type": "post", "error": "1.5V Sense Voltage Low"})
    if (bits[0] >> 3 & 1):
        errors.append({"type": "post", "error": "1.5V Sense Voltage High"})
    if (bits[0] >> 4 & 1):
        errors.append({"type": "post", "error": "DC Bus Voltage High"})
    if (bits[0] >> 5 & 1):
        errors.append({"type": "post", "error": "DC Bus Voltage Low"})
    if (bits[0] >> 6 & 1):
        errors.append({"type": "post", "error": "Pre-charge Timeout"})
    if (bits[0] >> 7 & 1):
        errors.append({"type": "post", "error": "Pre-charge Voltage Failure"})

    if (bits[1] >> 0 & 1):
        errors.append({"type": "post", "error": "EEPROM Checksum Invalid"})
    if (bits[1] >> 1 & 1):
        errors.append({"type": "post", "error": "EEPROM Data Out of Range"})
    if (bits[1] >> 2 & 1):
        errors.append({"type": "post", "error": "EEPROM Update Required"})
    # bits[1] >> 3, 4, 5 are reserved 
    if (bits[1] >> 6 & 1):
        errors.append({"type": "post", "error": "Brake Shorted"})
    if (bits[1] >> 7 & 1):
        errors.append({"type": "post", "error": "Brake Open"})

    # Run faults low bits (2 Bytes)
    cursor.execute(
        "SELECT * FROM sensor_readings "
        "WHERE sensor_id = 1712 "
        "ORDER BY timestamp DESC LIMIT 1"
    )
    row = cursor.fetchall()
    if not row:                          # no fault data yet: return what we have
        cursor.close()
        return jsonify(errors)
    bits = int(row[0][3]).to_bytes(2, 'little')

    if (bits[0] >> 0 & 1):
        errors.append({"type": "run", "error": "Motor Over-speed Fault"})
    if (bits[0] >> 1 & 1):
        errors.append({"type": "run", "error": "Over-current Fault"})
    if (bits[0] >> 2 & 1):
        errors.append({"type": "run", "error": "Over-voltage Fault"})
    if (bits[0] >> 3 & 1):
        errors.append({"type": "run", "error": "Inverter Over-temperature Fault"})
    if (bits[0] >> 4 & 1):
        errors.append({"type": "run", "error": "Accelerator Input Shorted Fault"})
    if (bits[0] >> 5 & 1):
        errors.append({"type": "run", "error": "Accelerator Input Open Fault"})
    if (bits[0] >> 6 & 1):
        errors.append({"type": "run", "error": "Direction Command Fault"})
    if (bits[0] >> 7 & 1):
        errors.append({"type": "run", "error": "Inverter Response Time-out Fault"})

    if (bits[1] >> 0 & 1):
        errors.append({"type": "run", "error": "Hardware Gate/Desaturation Fault"})
    if (bits[1] >> 1 & 1):
        errors.append({"type": "run", "error": "Hardware Over-current Fault"})
    if (bits[1] >> 2 & 1):
        errors.append({"type": "run", "error": "Under-voltage Fault"})
    if (bits[1] >> 3 & 1):
        errors.append({"type": "run", "error": "CAN Command Message Lost Fault"})
    if (bits[1] >> 4 & 1):
        errors.append({"type": "run", "error": "Motor Over-temperature Fault"})
    # bits[1] >> 5, 6, 7 are reserved

    # Post faults high bits (2 Bytes)
    cursor.execute(
        "SELECT * FROM sensor_readings "
        "WHERE sensor_id = 1713 "
        "ORDER BY timestamp DESC LIMIT 1"
    )
    row = cursor.fetchall()
    if not row:                          # no fault data yet: return what we have
        cursor.close()
        return jsonify(errors)
    bits = int(row[0][3]).to_bytes(2, 'little')

    if (bits[0] >> 0 & 1):
        errors.append({"type": "run", "error": "Brake Input Shorted Fault"})
    if (bits[0] >> 1 & 1):
        errors.append({"type": "run", "error": "Brake Input Open Fault"})
    if (bits[0] >> 2 & 1):
        errors.append({"type": "run", "error": "Module A Over-temperature Fault"})
    if (bits[0] >> 3 & 1):
        errors.append({"type": "run", "error": "Module B Over-temperature Fault"})
    if (bits[0] >> 4 & 1):
        errors.append({"type": "run", "error": "Module C Over-temperature Fault"})
    if (bits[0] >> 5 & 1):
        errors.append({"type": "run", "error": "PCB Over-temperature"})
    if (bits[0] >> 6 & 1):
        errors.append({"type": "run", "error": "GDB1 Over-temperature"})
    if (bits[0] >> 7 & 1):
        errors.append({"type": "run", "error": "GDB2 Over-temperature"})

    if (bits[1] >> 0 & 1):
        errors.append({"type": "run", "error": "GDB3 Over-temperature"})
    if (bits[1] >> 1 & 1):
        errors.append({"type": "run", "error": "Current Sensor Fault"})
    if (bits[1] >> 2 & 1):
        errors.append({"type": "run", "error": "Gate Driver Over-voltage"})
    # bits[1] >> 3 reserved
    if (bits[1] >> 4 & 1):
        errors.append({"type": "run", "error": "Hardware Over-voltage"})
    # bits[1] >> 5 reserved
    if (bits[1] >> 6 & 1):
        errors.append({"type": "run", "error": "Resolver Fault"})
    # bits[1] >> 7 reserved
    
    cursor.close()
    return jsonify(errors)

""" 
SD CARD UPLOAD
"""

# where uploaded SD card databases are stored (a folder next to app.py)
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
UPLOADED_DB = os.path.join(UPLOAD_FOLDER, 'sd_upload.db')

# /upload
#
# receives a .db file from the SD page, checks that it's a Houston database
# (has a sensor_readings table), and saves it as uploads/sd_upload.db.
# returns JSON with how many readings it holds, or an error.
@app.route('/upload', methods = ['POST'])
def upload_db():
    if 'file' not in request.files:
        return jsonify({"error": "No file was sent"}), 400
    file = request.files['file']
    if not file.filename.endswith('.db'):
        return jsonify({"error": "Not a .db file"}), 400
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    temp_path = UPLOADED_DB + '.tmp'
    file.save(temp_path)
    try:
        conn = sqlite3.connect(temp_path)
        count = conn.execute("SELECT COUNT(*) FROM sensor_readings").fetchone()[0]
        conn.close()
    except sqlite3.DatabaseError:
        os.remove(temp_path)
        return jsonify({"error": "This file isn't a Houston database (no sensor_readings table)"}), 400
    os.replace(temp_path, UPLOADED_DB)
    return jsonify({"message": "Upload successful", "readings": count})


# get_sd_db
#
# opens the uploaded SD card database, or returns None if nothing has been
# uploaded yet. Kept separate from get_db() so the live database is never touched.
def get_sd_db():
    if not os.path.exists(UPLOADED_DB):
        return None
    conn = sqlite3.connect(UPLOADED_DB)
    conn.row_factory = sqlite3.Row      # rows can be turned into dictionaries
    return conn

# /sd/sensors
#
# returns every unique sensor (id, name, unit) in the uploaded file, ordered by id.
# Same idea as /unique_sensors, but reads the uploaded file instead of the live database.
@app.route('/sd/sensors')
def get_sd_sensors():
    conn = get_sd_db()
    if conn is None:
        return jsonify({"error": "No SD file uploaded yet"}), 404
    rows = conn.execute(
        "SELECT DISTINCT sensor_id, name, unit FROM sensor_readings ORDER BY sensor_id"
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])

# /sd/data/<sensor_id>
#
# returns every reading for one sensor in the uploaded file, oldest first.
@app.route('/sd/data/<int:sensor_id>')
def get_sd_data(sensor_id):
    conn = get_sd_db()
    if conn is None:
        return jsonify({"error": "No SD file uploaded yet"}), 404
    rows = conn.execute(
        "SELECT * FROM sensor_readings WHERE sensor_id = ? ORDER BY reading_id",
        (sensor_id,)
    ).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


"""
LIVE PUSH (WEBSOCKETS)
"""

# the background task that sends data to every open dashboard (None until started)
push_thread = None
push_thread_lock = threading.Lock()

# how often (in seconds) to check the database for new readings to push
PUSH_INTERVAL = 0.2

# push_new_readings
#
# Runs in the background. Every PUSH_INTERVAL seconds, checks the database for
# readings newer than the last one it sent, and pushes them to every connected
# browser as one batch, as a 'new_readings' message.
def push_new_readings():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    # start from the newest reading that exists right now, so only NEW readings
    # get pushed (older ones are loaded through /get_since when a graph opens)
    newest = conn.execute("SELECT MAX(reading_id) FROM sensor_readings").fetchone()[0]
    last_sent = newest or 0

    while True:
        try:
            rows = conn.execute(
                "SELECT * FROM sensor_readings WHERE reading_id > ? "
                "ORDER BY reading_id LIMIT 2000",
                (last_sent,)).fetchall()
        except sqlite3.OperationalError:
            rows = []    # database busy for a moment: just try again next time

        if rows:
            last_sent = rows[-1]["reading_id"]
            socketio.emit('new_readings', [dict(r) for r in rows])

        socketio.sleep(PUSH_INTERVAL)


@socketio.on('connect')
def on_connect():
    global push_thread
    with push_thread_lock:
        if push_thread is None:
            push_thread = socketio.start_background_task(push_new_readings)




"""
DATABASE INITIALIZATION
"""

# Get database object. If it does not exists, create it
def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row # Optional: access rows as dictionary-like objects
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

# main driver function

#############################################################################
# TODO: get latest sensor readings from db, write it into index.html        #
#############################################################################

if __name__ == '__main__':
    with app.app_context():
        db = get_db()
        cursor = db.cursor()

        # drop table containing old data on restart
        cursor.execute("DROP TABLE IF EXISTS sensor_readings")
        
        # initialize database with columns | ID, NAME, DATA, TIMESTAMP |

        cursor.execute("CREATE TABLE IF NOT EXISTS sensor_readings (" \
        "reading_id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "sensor_id INTEGER, " \
        "name TEXT NOT NULL," \
        "data REAL," \
        "unit TEXT," \
        "timestamp DATETIME" \
        ")")
        db.commit()
        cursor.close()


    # Runs the app using socketio for real-time data updates from the
    # shared memory.
    socketio.run(app, host="0.0.0.0", port=5001, debug = True, allow_unsafe_werkzeug=True)






###############################################################################
###############################################################################
###############################################################################

# TODO : use identical logic to instead grab from SQLite database

# Reads the shared memory and creates an array called data that contains the
# first 4 elements of the shared memory array.
# def read_shm():
#     try:
#         existing_shm = shared_memory.SharedMemory(name="mem123")
#         arr = np.ndarray(shape=10, dtype=np.float32, buffer=existing_shm.buf)
#         # Convert array to string for display
#         data = [arr[i].tolist() for i  in range(3)]
#         existing_shm.close()

#         return data
#     except FileNotFoundError:
#         return ["Error: Read from Shared Memory Failed."]

# # Emits the signal 'update_data' to the index.html file to run the javascript
# # code in the file.
# def background_thread():
#     while True:
#         shm_data = read_shm()
#         socketio.emit('update_data', {'array_data': shm_data})
#         time.sleep(0.5)

# # Creates a background thread that continously updates the display with
# # updated data from the shared memory.
# thread = threading.Thread(target = background_thread, daemon = True)
# thread.start()


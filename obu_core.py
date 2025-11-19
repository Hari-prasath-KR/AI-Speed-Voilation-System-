import numpy as np
import time
from datetime import datetime
from filterpy.kalman import KalmanFilter
from filterpy.common import Q_discrete_white_noise
import requests

# --- SIMULATION PARAMETERS ---
# State Vector: [x, y, vx, vy] (position in meters and velocity in m/s)
initial_state = np.array([0., 0., 0., 0.])
# Time step (sensor frequency)
dt = 0.1
# Speed Limit (m/s) - 60 km/h = 16.67 m/s
ALLOWED_SPEED_MS = 16.67
# Simulation start lat/lon
SIMULATION_LAT = 10.9988
SIMULATION_LON = 76.9602
# Approx meters per degree (approx)
METERS_PER_DEGREE = 111320.0
# API URL for the backend (optional)
CMS_API_URL = "http://127.0.0.1:5000/api/violation/report"


def generate_noisy_data(t):
    """
    Simulates a car's movement and adds noise typical of GPS sensors.
    Returns measurement vector Z = [lat, lon, vx_meas, vy_meas],
    the true speed (vx), and lat/lon measurement separately.
    """
    # True motion model for x-direction (simple piecewise)
    if t < 5.0:
        true_vx = 10.0
        true_ax = 0.0
    elif t < 15.0:
        true_ax = 3.0
        true_vx = 10.0 + true_ax * (t - 5.0)
    else:
        true_ax = 0.0
        true_vx = 40.0

    # Compute rough true position (simple integration)
    if t < 5.0:
        true_x = true_vx * t
    else:
        # at t=5 true_x ~ 50 (10*5), then add further motion during accel
        true_x = 50.0 + (10.0 * (t - 5.0) + 0.5 * true_ax * (t - 5.0) ** 2)

    # Add measurement noise
    pos_noise = 2.0
    vel_noise = 1.0

    measured_x = true_x + np.random.randn() * pos_noise
    measured_vx = true_vx + np.random.randn() * vel_noise

    # Convert meters to lat/lon (approx). Keep lon constant for simplicity.
    measured_lat = SIMULATION_LAT + measured_x / METERS_PER_DEGREE
    measured_lon = SIMULATION_LON + 0.0

    # Z = [lat, lon, vx, vy]
    return np.array([measured_lat, measured_lon, measured_vx, 0.0]), true_vx, measured_lat, measured_lon


def initialize_kf():
    """
    Initializes a linear KalmanFilter with:
      state = [x, y, vx, vy] (meters, meters, m/s, m/s)
      measurements = [lat_offset, lon_offset, vx, vy] where lat_offset = lat - SIMULATION_LAT
    """
    kf = KalmanFilter(dim_x=4, dim_z=4)

    # State transition matrix F for constant velocity model
    kf.F = np.array([
        [1., 0., dt, 0.],
        [0., 1., 0., dt],
        [0., 0., 1., 0.],
        [0., 0., 0., 1.]
    ])

    # Measurement matrix H maps state (meters, m/s) -> measurements:
    # lat_offset = x / METERS_PER_DEGREE, lon_offset = y / METERS_PER_DEGREE
    kf.H = np.array([
        [1.0 / METERS_PER_DEGREE, 0., 0., 0.],
        [0., 1.0 / METERS_PER_DEGREE, 0., 0.],
        [0., 0., 1., 0.],
        [0., 0., 0., 1.]
    ])

    # Initial state estimate
    kf.x = initial_state.reshape((4, 1))

    # Initial covariance
    kf.P = np.diag([5.0, 5.0, 5.0, 5.0])

    # Measurement noise covariance R (variance terms)
    lat_std_m = 20.0 / METERS_PER_DEGREE  # ~ degrees
    lon_std_m = 20.0 / METERS_PER_DEGREE
    vel_std = 1.0
    kf.R = np.diag([lat_std_m**2, lon_std_m**2, vel_std**2, vel_std**2])

    # Process noise Q (model uncertainty). Using discrete white noise generator and then expand/adjust.
    # Q_discrete_white_noise returns a 2x2 for position-velocity pairs; we will build a block diag for x and y.
    q_block = Q_discrete_white_noise(dim=2, dt=dt, var=0.5)  # tune var as needed
    # Build 4x4 Q from two 2x2 blocks
    kf.Q = np.block([
        [q_block, np.zeros((2, 2))],
        [np.zeros((2, 2)), q_block]
    ])

    return kf


def run_obu_simulation():
    kf = initialize_kf()

    print("--- OBU Speed Monitoring System Initialized ---")
    print(f"Road Speed Limit: {ALLOWED_SPEED_MS:.2f} m/s ({ALLOWED_SPEED_MS * 3.6:.0f} km/h)\n")

    max_time = 20.0
    t = 0.0

    while t < max_time:
        # 1. Get noisy measurement
        Z, true_speed, meas_lat, meas_lon = generate_noisy_data(t)

        # Prepare measurement for Kalman (subtract constant offset for lat/lon)
        z = np.array([
            Z[0] - SIMULATION_LAT,
            Z[1] - SIMULATION_LON,
            Z[2],
            Z[3]
        ]).reshape((4, 1))

        # 2. Predict & Update
        kf.predict()
        kf.update(z)

        # 3. Filtered speed
        filtered_vx = float(kf.x[2])
        filtered_vy = float(kf.x[3])
        filtered_speed = np.sqrt(filtered_vx**2 + filtered_vy**2)

        # 4. Violation check
        violation_tolerance = 1.0
        if filtered_speed > ALLOWED_SPEED_MS + violation_tolerance:
            violation_status = "**!!! SPEED VIOLATION !!!**"
            report = {
                "car_number": "TN-45-AH-1234",
                "current_location": f"{SIMULATION_LAT + float(kf.x[0]) / METERS_PER_DEGREE:.6f}," \
                                    f"{SIMULATION_LON + float(kf.x[1]) / METERS_PER_DEGREE:.6f}",
                "allowed_speed_ms": ALLOWED_SPEED_MS,
                "current_speed_ms": float(filtered_speed),
                "timestamp": datetime.now().isoformat()
            }

            # send report if backend available
            try:
                response = requests.post(CMS_API_URL, json=report, timeout=2.0)
                if response.status_code in (200, 201):
                    print(f"  [REPORT SENT SUCCESSFULLY]: ID {response.json().get('violation_id')}")
                else:
                    print(f"  [REPORT FAILED]: Status {response.status_code}")
            except requests.exceptions.RequestException:
                print("  [REPORT FAILED]: Could not connect to CMS API.")
        else:
            violation_status = "Speed OK"

        # 5. Print outputs
        est_lat = SIMULATION_LAT + float(kf.x[0]) / METERS_PER_DEGREE
        est_lon = SIMULATION_LON + float(kf.x[1]) / METERS_PER_DEGREE

        print(f"Time: {t:.1f}s | True: {true_speed:.1f} m/s | Meas: {Z[2]:.1f} m/s | "
              f"Filtered: {filtered_speed:.1f} m/s | Status: {violation_status} | "
              f"Est Loc: ({est_lat:.6f}, {est_lon:.6f})")

        t += dt
        # small sleep so console isn't flooded, keep simulation time realistic
        time.sleep(dt * 0.1)


if __name__ == "__main__":
    run_obu_simulation()

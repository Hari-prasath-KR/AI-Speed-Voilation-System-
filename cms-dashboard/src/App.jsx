// src/App.jsx
import React, { useState, useEffect } from 'react';
import './App.css';

// The URL where your Flask backend is running
const API_URL = 'http://127.0.0.1:5000/api/violations';
// Speed Limit for display consistency
const ALLOWED_SPEED_KMH = 60; 

function App() {
  const [violations, setViolations] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    // Function to fetch data from the Flask API
    const fetchViolations = async () => {
      try {
        const response = await fetch(API_URL);
        if (!response.ok) {
          throw new Error(`HTTP error! Status: ${response.status}`);
        }
        const data = await response.json();
        setViolations(data);
      } catch (err) {
        console.error("Error fetching data:", err);
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };

    // Fetch immediately, and then poll every 3 seconds to get new data 
    // without manual refresh (like a real monitoring system).
    fetchViolations();
    const intervalId = setInterval(fetchViolations, 3000); 

    // Cleanup function to clear the interval when the component unmounts
    return () => clearInterval(intervalId);
  }, []);

  if (loading) return <div className="loading">Loading CMS Dashboard...</div>;
  if (error) return <div className="error">Error: Could not connect to API ({error}). Is Flask running?</div>;

  return (
    <div className="cms-dashboard">
      <h1>Speed Violation Monitoring System</h1>
      <p className="status-bar">
        System Status: **Active** | Total Violations Recorded: **{violations.length}** | Speed Limit: {ALLOWED_SPEED_KMH} km/h
      </p>
      
      {violations.length === 0 ? (
        <div className="no-violations">No speed violations recorded yet.</div>
      ) : (
        <div className="table-container">
          <table>
            <thead>
              <tr>
                <th>Time (UTC)</th>
                <th>Car ID</th>
                <th>Current Speed</th>
                <th>Limit Exceeded By</th>
                <th>Location (Lat/Lon)</th>
              </tr>
            </thead>
            <tbody>
              {violations.map((v) => {
                // Convert m/s to km/h for display
                const currentSpeedKmh = (v.current_speed_ms * 3.6).toFixed(1);
                const marginKmh = (v.violation_margin * 3.6).toFixed(1);
                
                // Format timestamp
                const formattedTime = new Date(v.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
                const formattedDate = new Date(v.timestamp).toLocaleDateString();

                return (
                  <tr key={v.id} className="violation-row">
                    <td>{formattedTime} <br />{formattedDate}</td>
                    <td className="car-id">{v.car_number}</td>
                    <td className="speed-value">{currentSpeedKmh} km/h</td>
                    <td className="margin-value">{marginKmh} km/h</td>
                    <td className="location-data">
                      {v.latitude.toFixed(6)}, {v.longitude.toFixed(6)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default App;
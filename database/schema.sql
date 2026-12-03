CREATE TABLE IF NOT EXISTS vehicle_events (
    id SERIAL PRIMARY KEY,
    vehicle_id INT NOT NULL,
    vehicle_type VARCHAR(30) NOT NULL,
    color VARCHAR(30) NOT NULL,
    direction VARCHAR(20) NOT NULL,
    timestamp TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_vehicle_events_ts ON vehicle_events (timestamp DESC);

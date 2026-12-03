-- PostgreSQL schema for Real-Time Vehicle Analytics Pipeline

CREATE TABLE IF NOT EXISTS vehicle_events (
    id SERIAL PRIMARY KEY,
    vehicle_id INTEGER NOT NULL,
    vehicle_type VARCHAR(50) NOT NULL DEFAULT 'vehicle',
    vehicle_color VARCHAR(30) NOT NULL DEFAULT 'Unknown',
    direction VARCHAR(20) NOT NULL DEFAULT 'inbound',
    confidence FLOAT DEFAULT 0.0,
    event_timestamp TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Indexes to keep dashboard aggregation and live table queries fast
CREATE INDEX IF NOT EXISTS idx_vehicle_events_timestamp
    ON vehicle_events (event_timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_vehicle_events_color
    ON vehicle_events (vehicle_color);

CREATE INDEX IF NOT EXISTS idx_vehicle_events_type
    ON vehicle_events (vehicle_type);

CREATE INDEX IF NOT EXISTS idx_vehicle_events_vehicle_id
    ON vehicle_events (vehicle_id);

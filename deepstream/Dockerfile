FROM nvcr.io/nvidia/deepstream:7.0-triton-multiarch

WORKDIR /app

# Install Python bindings and PostgreSQL / ZeroMQ clients
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3-pip \
    python3-gi \
    python3-gst-1.0 \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

RUN pip3 install --no-cache-dir \
    psycopg2-binary \
    python-dotenv \
    pyzmq

COPY deepstream/ /app/deepstream/
COPY models/ /app/models/

ENV PYTHONUNBUFFERED=1
CMD ["python3", "/app/deepstream/deepstream_vehicle_analytics.py"]

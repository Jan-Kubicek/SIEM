FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .

# CAP_NET_RAW must remain effective for Scapy's ARP sockets. Compose drops all
# capabilities except NET_RAW and keeps the container filesystem read-only.
CMD ["python", "/app/app.py"]

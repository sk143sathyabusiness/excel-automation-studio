# Render web service image for the Python backend.
# The Rust API in backend_rust/ is incomplete (it answers "Not implemented" to
# upload, discover, preview and save), so the cloud service must run this image.
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend ./backend
COPY frontend ./frontend
COPY templates ./templates

ENV EAS_HOSTED=1 PYTHONUNBUFFERED=1 PORT=10000
EXPOSE 10000

CMD ["sh", "-c", "python backend/studio.py --no-browser --host 0.0.0.0 --port ${PORT:-10000}"]

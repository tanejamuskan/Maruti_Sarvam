FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    BOOKINGS_DB=/app/data/bookings.db

RUN useradd --create-home --uid 10001 appuser
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY --chown=appuser:appuser . .
RUN mkdir -p /app/data && chown appuser:appuser /app/data

USER appuser
# Pre-download VAD / turn-detector weights and build the places file so cold starts are fast.
RUN python agent.py download-files && python -c "from maruti.knowledge import build_places_db; build_places_db()"

CMD ["python", "agent.py", "start"]

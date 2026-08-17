FROM python:3.12-slim

WORKDIR /app

COPY server/requirements.txt server/requirements.txt
RUN pip install --no-cache-dir -r server/requirements.txt

COPY index.html styles.css script.js ./
COPY images ./images
COPY server ./server

ENV TICKTALK_DB_PATH=/data/ticktalk.db
EXPOSE 8080

CMD ["gunicorn", "--chdir", "server", "-b", "0.0.0.0:8080", "app:app"]

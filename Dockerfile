FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml .
RUN pip install --no-cache-dir -e .

COPY k8s_speaker_scout/ ./k8s_speaker_scout/

VOLUME /data

CMD ["python", "-m", "k8s_speaker_scout", "schedule"]

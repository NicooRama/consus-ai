FROM python:3.12-slim

# System libs required by audio/voice packages (pyttsx3, sounddevice, SpeechRecognition)
RUN apt-get update && apt-get install -y --no-install-recommends \
    espeak \
    libespeak-dev \
    libportaudio2 \
    portaudio19-dev \
    libasound2 \
    flac \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
# Pre-install CPU-only torch so openai-whisper doesn't pull in CUDA (~2 GB of NVIDIA libs)
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY pyproject.toml .

RUN mkdir -p logs

RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

ENV PYTHONPATH=/app/src

EXPOSE 8000

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]

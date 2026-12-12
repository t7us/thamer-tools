FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/* && useradd -m -u 10001 app
WORKDIR /app
COPY saqil.py .
ENV SAQIL_HOST=0.0.0.0 PYTHONUNBUFFERED=1
USER app
EXPOSE 8777
CMD ["python3", "saqil.py"]

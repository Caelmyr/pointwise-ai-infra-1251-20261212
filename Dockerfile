FROM python:3.11-slim
WORKDIR /app
COPY src /app/src
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
EXPOSE 24932
CMD ["python3", "-m", "paperreach", "--db", "/data/workshop.sqlite", "serve", "--host", "0.0.0.0", "--port", "24932"]

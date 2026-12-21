FROM pypy:3.10-slim
WORKDIR /app
COPY server.py dashboard.html /app/
ENV PYTHONUNBUFFERED=1
CMD ["python", "/app/server.py"]

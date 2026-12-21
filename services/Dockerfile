# One recipe for all four Python services: docker build --build-arg SERVICE=booking_api services/
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip "setuptools>=78.1.1" && pip install --no-cache-dir -r requirements.txt \
    && rm -f /usr/local/lib/python3.12/ensurepip/_bundled/setuptools-*.whl   # old copy bundled with Python (CVE-2025-47273), unused
ARG SERVICE
COPY common ./common
COPY ${SERVICE}/main.py ./main.py
USER 10001
EXPOSE 8000 9000
CMD ["python", "main.py"]

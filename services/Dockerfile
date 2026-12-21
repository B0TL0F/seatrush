# One recipe for all four Python services: docker build --build-arg SERVICE=booking_api services/
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
# pip, setuptools and wheel are only needed to install; removing them shrinks the attack surface
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -r requirements.txt \
    && pip uninstall -y pip setuptools wheel
ARG SERVICE
COPY common ./common
COPY ${SERVICE}/main.py ./main.py
USER 10001
EXPOSE 8000 9000
CMD ["python", "main.py"]

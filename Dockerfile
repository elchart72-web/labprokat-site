FROM python:3.12-slim
WORKDIR /app
# Debian пакеттерінің қауіпсіздік жаңартулары (Trivy тапқан, түзетуі шыққан осалдықтар)
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn
COPY . .
RUN useradd -m app && chown -R app /app
USER app
EXPOSE 8000
CMD ["gunicorn", "-w", "3", "-b", "0.0.0.0:8000", "app:app"]

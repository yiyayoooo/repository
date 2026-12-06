FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    YIYAYO_DB=/app/data/yiyayo.db

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

EXPOSE 12001
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "12001"]

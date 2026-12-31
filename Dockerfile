FROM python:3.12-slim
WORKDIR /app
COPY broker broker
COPY notify notify
COPY scanner scanner
COPY trader trader
COPY data data
ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "trader.runner"]

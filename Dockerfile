FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home ringbot && mkdir /data && chown ringbot:ringbot /data && chmod 700 /data
COPY ring_bot.py ring_client.py permissions.py LICENSE ./
USER ringbot
ENV RINGBOT_DATA_DIR=/data PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python", "ring_bot.py"]
CMD ["run"]

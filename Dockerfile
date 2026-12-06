FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY vtf vtf
ENTRYPOINT ["python", "-m", "vtf"]
CMD ["all", "--seed", "7", "--per-cell", "12", "--out", "/app/out"]

FROM python:3.14-slim

# Shows print() output in Render's logs right away.
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Installed before the code is copied in, so changing code doesn't reinstall everything.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["python", "-m", "app.main"]

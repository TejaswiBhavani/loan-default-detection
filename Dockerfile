FROM node:22-alpine AS frontend
WORKDIR /app
COPY frontend/package*.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM python:3.13-slim
# LightGBM needs the OpenMP library
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
COPY --from=frontend /app/dist ./frontend/dist
RUN useradd --create-home app && mkdir data && chown app data
USER app
ENV HOST=0.0.0.0 PORT=8000 PYTHONUNBUFFERED=1
VOLUME /app/data
EXPOSE 8000
WORKDIR /app/backend
CMD ["python", "-m", "loanpredict"]

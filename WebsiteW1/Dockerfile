FROM node:24-bookworm-slim AS build
WORKDIR /src
COPY WebsiteW1/package*.json WebsiteW1/
RUN npm ci --prefix WebsiteW1
COPY WebsiteW1 WebsiteW1
COPY WebsiteW0 WebsiteW0
COPY docs/W212/source-scope.csv docs/W212/
COPY kk/web/app.js kk/web/app.js
COPY kk/avatars.json kk/
RUN npm run build --prefix WebsiteW1

FROM python:3.12-slim
WORKDIR /opt/kkarta
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 KK_DB=/app/data/website-w1.sqlite KK_BIND=0.0.0.0 PORT=8080 KK_MODE=telegram KK_ACCOUNTS=1 KK_WEBSITE_W1=1
RUN apt-get update && apt-get install -y --no-install-recommends fonts-liberation fonts-dejavu-core tzdata && rm -rf /var/lib/apt/lists/* && useradd --uid 10001 --system kk && mkdir -p /app/data && chown kk /app/data && chmod 700 /app/data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip check
COPY kk kk
COPY kk_classic kk_classic
COPY --from=build /src/kk/w1 kk/w1
COPY ops/entrypoint.py .
ENTRYPOINT ["python","/opt/kkarta/entrypoint.py"]
CMD ["python","-m","kk"]
EXPOSE 8080

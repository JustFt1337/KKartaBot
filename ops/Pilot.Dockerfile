FROM node:24-bookworm-slim AS build
WORKDIR /src
COPY WebsiteW1/package*.json WebsiteW1/
RUN npm ci --prefix WebsiteW1
COPY WebsiteW1 WebsiteW1
COPY WebsiteW0 WebsiteW0
COPY docs/W212/source-scope.csv docs/W212/
COPY kk/web/app.js kk/web/app.js
COPY kk/avatars.json kk/
RUN npm run build --prefix WebsiteW1 -- --mode pilot

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 KK_DB=/app/data/kk.sqlite KK_BIND=0.0.0.0 PORT=8080 KK_MODE=telegram KK_BOT_USERNAME=KKarta_app
# Explicit opt-in deployment branch for Phase A on the existing KARTA bot.
ENV KK_ACCOUNTS=1 KK_DB=/app/data/kk-account.sqlite KK_PUBLIC_ORIGIN=https://kk.michaelswarm.site KK_AUTO_EDGE=1 KK_SMTP_HOST=smtp.resend.com KK_SMTP_USER=resend KK_SMTP_FROM="KARTA <no-reply@auth.michaelswarm.site>"
WORKDIR /opt/kkarta
RUN apt-get update && apt-get install -y --no-install-recommends fonts-liberation fonts-dejavu-core tzdata && rm -rf /var/lib/apt/lists/* && useradd --uid 10001 --system kk && mkdir -p /app/data && chown kk /app/data && chmod 700 /app/data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip check
COPY kk kk
COPY kk_classic kk_classic
COPY --from=build /src/kk/w1 kk/w1
# Private pilot artwork, pinned and verified at image build time.
ARG KK_INCLUDE_CLASSIC_ART=1
ENV KK_CLASSIC_ART=/opt/kkarta/classic-art
RUN if [ "$KK_INCLUDE_CLASSIC_ART" = "1" ]; then python -c "from pathlib import Path; from kk_classic.local_art import fetch_pack; p=fetch_pack(Path('/opt/kkarta/classic-art')); assert len(p)==41, len(p); print('Classic bitmap pack:', len(p))"; fi
COPY ops/entrypoint.py /opt/kkarta/entrypoint.py
ENTRYPOINT ["python","/opt/kkarta/entrypoint.py"]
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','8080')+'/health',timeout=3)"
CMD ["python","-m","kk"]

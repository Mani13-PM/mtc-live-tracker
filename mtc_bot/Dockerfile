# Build from the top folder of the repository:
#   docker build --tag mtc-bot --file mtc_bot/Dockerfile .
#   docker run --env TELEGRAM_BOT_TOKEN mtc-bot
FROM python:3.14-slim
WORKDIR /app
COPY mtc_bot/requirements.txt .
RUN pip install --no-cache-dir --requirement requirements.txt
# Leave out the integration's __init__.py, which needs Home Assistant.
COPY custom_components/mtc_live_tracker/board.py \
     custom_components/mtc_live_tracker/bus_type.py \
     custom_components/mtc_live_tracker/const.py \
     custom_components/mtc_live_tracker/finder.py \
     custom_components/mtc_live_tracker/limiter.py \
     custom_components/mtc_live_tracker/reclaim.py \
     custom_components/mtc_live_tracker/speed.py \
     custom_components/mtc_live_tracker/
COPY mtc_bot/*.py mtc_bot/
USER nobody
CMD ["python", "-m", "mtc_bot"]

FROM python:3.13.12-slim-bookworm

RUN groupadd --gid 10001 planner \
    && useradd --uid 10001 --gid 10001 --no-create-home planner \
    && install -d -o planner -g planner -m 0750 /data \
    && install -o planner -g planner -m 0640 /dev/null /data/.volume-init

WORKDIR /app
COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=planner:planner app.py ./app.py
COPY --chown=planner:planner static ./static

USER 10001:10001
EXPOSE 8080
CMD ["python", "/app/app.py", "serve"]

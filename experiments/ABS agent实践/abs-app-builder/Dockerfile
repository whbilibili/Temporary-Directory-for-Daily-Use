FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .

ENV ABS_DATA_DIR=/data
ENV ABS_HOST=0.0.0.0
ENV ABS_PORT=8000
VOLUME ["/data"]
EXPOSE 8000

CMD ["abs-agent"]


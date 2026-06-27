FROM python:3.11-slim

WORKDIR /app

# Install dependencies first for better layer caching.
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir -e .

COPY . .

EXPOSE 8000
ENV BAND_MODE=local \
    MB_HUMAN_MODE=api \
    MB_OUTPUT_DIR=/app/output

# Serve the dashboard + API by default.
CMD ["python", "-m", "marketing_band.cli", "serve", "--host", "0.0.0.0", "--port", "8000"]

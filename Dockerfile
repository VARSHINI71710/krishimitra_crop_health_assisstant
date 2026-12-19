# KrishiMitra container image
#
# Build & run locally:
#   docker build -t krishimitra .
#   docker run -p 7860:7860 krishimitra          -> http://localhost:7860
#
# Lightweight image WITHOUT TensorFlow (demo mode only, for 512 MB hosts like Render free):
#   docker build --build-arg INSTALL_TF=false -t krishimitra-lite .
#
# Works on Hugging Face Spaces (Docker SDK, port 7860, user 1000) and Render (uses $PORT).

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TF_CPP_MIN_LOG_LEVEL=2

# true = install TensorFlow so the trained model can run (image ~1.5 GB)
# false = skip it; the app runs in clearly labelled demo mode (image ~300 MB)
ARG INSTALL_TF=true

# Hugging Face Spaces runs containers as user id 1000
RUN useradd -m -u 1000 user
WORKDIR /home/user/app

# Install Python packages first (this layer is cached when only code changes)
COPY --chown=user requirements.txt .
RUN if [ "$INSTALL_TF" = "true" ]; then \
        pip install -r requirements.txt; \
    else \
        grep -iv "tensorflow" requirements.txt > /tmp/requirements-lite.txt && \
        pip install -r /tmp/requirements-lite.txt; \
    fi

# Copy the app (see .dockerignore for what is left out)
COPY --chown=user . .
RUN mkdir -p data/uploads models && chown -R user:user data models

USER user
ENV HOME=/home/user \
    PORT=7860

EXPOSE 7860

# Lets Docker (and Render) know when the app is healthy
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '7860') + '/api/health', timeout=4)" || exit 1

# $PORT is 7860 by default; Render sets its own value
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860} --proxy-headers --forwarded-allow-ips='*'"]

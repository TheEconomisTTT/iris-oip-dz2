FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
WORKDIR /app
COPY requirements.txt .
RUN --mount=type=secret,id=pip_cert,target=/etc/ssl/certs/ca-certificates.crt pip install --no-cache-dir --no-compile -r requirements.txt
ENV PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
COPY --chmod=644 main.py model.py iris.onnx MODEL-LICENSE.txt ./
ARG APP_VERSION=1.0.0
ENV APP_VERSION=${APP_VERSION}
USER 10001:10001
EXPOSE 8080
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]

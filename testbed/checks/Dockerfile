# The image Acceptance checks run in. It holds only the tools; the checks are mounted in.
FROM python:3.12-slim
RUN pip install --no-cache-dir pytest==9.1.1 requests==2.34.2
ENV PYTHONDONTWRITEBYTECODE=1

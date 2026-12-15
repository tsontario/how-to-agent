FROM python:3.12-slim
ARG SPEC_VERSION=2
ARG BUG=
ENV SPEC_VERSION=$SPEC_VERSION BUG=$BUG
COPY app.py /app/app.py
EXPOSE 8080
CMD ["python", "/app/app.py"]

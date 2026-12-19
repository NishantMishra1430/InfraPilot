FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 \ PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    unzip \
    ca-certificates \
    && ARCH="$(dpkg --print-architecture)" \
    && curl -fsSL "https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}/terraform_${TERRAFORM_VERSION}_linux_${ARCH}.zip" -o /tmp/terraform.zip \
    && unzip /tmp/terraform.zip -d /usr/local/bin \
    && rm -f /tmp/terraform.zip \
    && apt-get purge -y unzip \
    && apt-get autoremove -y \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY admin.py dev.py pyproject.toml ./
COPY core ./core

RUN pip install --no-cache-dir . \
&& useradd -m -u 1000 infrapilot

USER infrapilot

WORKDIR /workspace

ENTRYPOINT["infrapilot"]
CMD ["--help"]

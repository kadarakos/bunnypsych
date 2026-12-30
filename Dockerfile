FROM ghcr.io/astral-sh/uv:bookworm-slim

ARG TYPST_VERSION=0.15.1
ARG TARGETARCH=amd64

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_INSTALL_DIR=/opt/uv/python \
    PYTHONUNBUFFERED=1 \
    TYPST_PATH=/usr/local/bin/typst

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl tar xz-utils \
 && rm -rf /var/lib/apt/lists/*

# Official static Typst binary (no Rust toolchain in the image).
RUN case "${TARGETARCH}" in \
      amd64) triple="x86_64-unknown-linux-musl" ;; \
      arm64) triple="aarch64-unknown-linux-musl" ;; \
      *) echo "Unsupported architecture: ${TARGETARCH}" >&2; exit 1 ;; \
    esac \
 && curl -fLsS "https://github.com/typst/typst/releases/download/v${TYPST_VERSION}/typst-${triple}.tar.xz" -o /tmp/typst.tar.xz \
 && tar -xf /tmp/typst.tar.xz -C /tmp \
 && install -m 0755 "/tmp/typst-${triple}/typst" /usr/local/bin/typst \
 && rm -rf /tmp/typst.tar.xz "/tmp/typst-${triple}" \
 && typst --version

WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN uv python install "$(tr -d '[:space:]' < .python-version)" \
 && uv sync --frozen --no-dev --no-install-project

COPY app.py ./
COPY src/ ./src/
COPY .streamlit/ ./.streamlit/
COPY data/mock_calendar.json ./data/mock_calendar.json
RUN uv sync --frozen --no-dev

RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin bunnypsych \
 && mkdir -p /app/data/vaults \
 && chown -R bunnypsych:bunnypsych /app/data

USER bunnypsych
ENV PATH="/app/.venv/bin:${PATH}" \
    HOME=/home/bunnypsych \
    STREAMLIT_BROWSER_GATHERUSAGESTATS=false \
    STREAMLIT_SERVER_RUNONSAVE=false \
    STREAMLIT_SERVER_ENABLECORS=false

EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]

FROM docker.io/library/python:3.13-bookworm
RUN apt-get update && apt-get install -y curl build-essential pkg-config cmake
RUN curl https://sh.rustup.rs -sSf | sh -s -- -y --profile minimal --default-toolchain 1.98.0
ENV RUSTC_BOOTSTRAP=1
RUN python -m venv /opt/venv && /opt/venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
ENV VIRTUAL_ENV=/opt/venv
ENV PATH=/opt/venv/bin:/root/.cargo/bin:$PATH
ENV PYO3_PYTHON=/opt/venv/bin/python

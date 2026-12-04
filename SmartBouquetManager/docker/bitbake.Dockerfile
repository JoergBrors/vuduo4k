# Host environment for the OE layer. The official openatv/enigma2-buildenv
# compiles enigma2 natively and contains no BitBake host tooling.
FROM ubuntu@sha256:168a88cc61bdd95c8f871e3903d4e0a525e340c2b28a70dadd6d1503ecc7c391
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential ca-certificates chrpath cpio debianutils diffstat file gawk gcc g++ git \
    iputils-ping libacl1 locales lz4 make patch python3 python3-git python3-jinja2 python3-pexpect \
    python3-subunit rpcsvc-proto socat texinfo unzip wget xz-utils zstd \
 && locale-gen en_US.UTF-8 && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home builder && mkdir -p /work && chown builder /work
ENV LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8
USER builder
WORKDIR /work

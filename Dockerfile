FROM ghcr.io/immich-app/postgres@sha256:144b4be6d13f09516a9044244f1bf12c0719146540a532b946eb469ffa913a1c AS client
USER root
RUN set -eu; bin=/usr/lib/postgresql/19/bin/psql; mkdir /client; cp "$bin" /client; ldd "$bin" | awk '$2=="=>" && $3 ~ /^\// { print $3 }' | while read lib; do case "${lib##*/}" in libc.so.*|libm.so.*|libresolv.so.*) continue;; esac; cp -L "$lib" /client/; done
FROM python@sha256:139b4d7d7a59d354cc889099e972f4b3e1652b71ee03209024e74c76660d8ac7
WORKDIR /app
COPY --from=client /client /opt/client
COPY --chmod=0444 guard.py store.py restore.py pairing.py outbox.py receipt.py framing.py protocol.py VERSION publisher.py resolver.py ./
USER 65432:65432
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ARG VERSION
LABEL org.opencontainers.image.version=$VERSION
HEALTHCHECK --interval=60s --timeout=10s CMD ["python","-c","import urllib.request;urllib.request.urlopen('http://127.0.0.1:8741/health',timeout=8)"]
ENTRYPOINT ["python","guard.py"]

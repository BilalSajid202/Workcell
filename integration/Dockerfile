# The operator stages this Debian 12 / CPython 3.12 / PostgreSQL 15 base locally.
ARG BASE=deployproof-dev:3.12
FROM ${BASE} AS packages
USER root
WORKDIR /packages
COPY .stage/ .
COPY SHA256SUMS .
RUN sha256sum -c SHA256SUMS && mkdir /redis /client && \
    for pkg in debs/*.deb; do dpkg-deb -x "$pkg" /redis; done && \
    dpkg-deb -x docker.io_*.deb /client && \
    python -m pip --disable-pip-version-check install --no-index --no-deps --target /app wheels/*.whl

FROM ${BASE} AS launcher
USER root
COPY --from=packages /client/usr/bin/docker /usr/local/bin/docker
RUN docker --version
USER 1000

FROM ${BASE} AS runtime-files
USER root
COPY --from=packages /redis/usr/ /usr/
COPY --from=packages /app/ /opt/cell/
COPY service.py /opt/cell/
COPY runtime_fs.py LICENSE /
RUN --mount=type=bind,from=packages,source=/packages/debs,target=/packages/debs python /runtime_fs.py

FROM scratch AS backend
COPY --from=runtime-files /service-root/ /
ENV PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
ENV PATH=/usr/local/bin:/usr/bin:/bin:/sbin LANG=C.UTF-8
WORKDIR /opt/cell
USER 1000
RUN redis-server --version && python -c "import celery, redis, psycopg" && test -x /usr/lib/postgresql/15/bin/initdb
CMD ["/usr/local/bin/python", "--version"]

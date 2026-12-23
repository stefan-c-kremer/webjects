FROM python:3.13-slim-bookworm AS build
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev libldap2-dev libsasl2-dev libssl-dev
COPY Webjects-Server.zip /tmp/
RUN python -m zipfile -e /tmp/Webjects-Server.zip /opt && cd /opt/Webjects-Server && python -m pip wheel --wheel-dir /wheels -r requirements-ldap.txt

FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends libldap-2.5-0 libsasl2-2 ca-certificates vim-nox && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/Webjects-Server
COPY --from=build /opt/Webjects-Server/ ./
COPY --from=build /wheels/ /wheels/
RUN python -m pip install --no-index --find-links=/wheels -r requirements-ldap.txt && rm -rf /wheels && python -B -c "import ldap, webjects.course, webjects.transport"
USER 65532:65532
ENTRYPOINT ["python","-B","-m","webjects.course"]

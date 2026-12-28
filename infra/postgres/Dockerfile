FROM postgres:17-bookworm

COPY init/01-test-database.sh /docker-entrypoint-initdb.d/01-test-database.sh
RUN chmod 0755 /docker-entrypoint-initdb.d/01-test-database.sh

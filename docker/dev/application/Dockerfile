# The digest pins PHP, Apache, WordPress and the bundled Twenty Twenty-Four theme.
# Build with docker/dev/application as the entire context, separate from the QA image.
FROM wordpress:6.8-php8.2-apache@sha256:1e6215749283955d5c9ffea6c297651ed23cdfdbb91677ad7abd705b2682f2cf

COPY versions.env package.sh /opt/application/
# The upstream entrypoint seeds an empty document root from /usr/src/wordpress.
# Installing into /var/www/html during build would target its runtime volume.
RUN bash /opt/application/package.sh

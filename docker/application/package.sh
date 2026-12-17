#!/usr/bin/env bash
# Assemble the distribution once, before a database or any store secrets exist.
set -euo pipefail
source /opt/application/versions.env
cd /usr/src/wordpress

test "$(php -r 'require "wp-includes/version.php"; echo $wp_version;')" = "$WORDPRESS_VERSION"
grep -Fx "Version: $THEME_VERSION" wp-content/themes/twentytwentyfour/style.css

# The WordPress.org ZIPs contain a plugin directory. The GitHub ZIP instead
# has the plugin PHP file at its root, so give it an explicit directory.
install_archive() {
    local url=$1 checksum=$2 destination=$3
    curl --fail --silent --show-error --location --proto '=https' \
        --max-time 180 "$url" -o /tmp/plugin.zip
    printf '%s  /tmp/plugin.zip\n' "$checksum" | sha256sum --check -
    php -r '
        $zip = new ZipArchive();
        if ($zip->open("/tmp/plugin.zip") !== true || !$zip->extractTo($argv[1])) {
            exit(1);
        }
    ' "$destination"
    rm /tmp/plugin.zip
}

plugins=wp-content/plugins
install_archive "https://downloads.wordpress.org/plugin/woocommerce.$WOOCOMMERCE_VERSION.zip" \
    "$WOOCOMMERCE_SHA256" "$plugins"
install_archive "https://downloads.wordpress.org/plugin/wp-graphql.$WPGRAPHQL_VERSION.zip" \
    "$WPGRAPHQL_SHA256" "$plugins"
install_archive "https://github.com/wp-graphql/wp-graphql-woocommerce/releases/download/v$WPGRAPHQL_WOOCOMMERCE_VERSION/wp-graphql-woocommerce.zip" \
    "$WPGRAPHQL_WOOCOMMERCE_SHA256" "$plugins/wp-graphql-woocommerce"

# The upstream JWT README embeds an example RSA private key. The runtime
# library and license stay intact, but the example must never enter a layer.
rm "$plugins/wp-graphql-woocommerce/vendor/firebase/php-jwt/README.md"

# Relative paths let the runtime check verify the actual served files, even
# when the document root is a volume. Runtime-generated wp-config.php is absent.
find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > /opt/application/files.sha256

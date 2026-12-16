"""Start a disposable copy of a locally built WooCommerce image and check readiness.

Run from any directory with Python 3 and Docker Compose v2 or newer. The check
owns a unique project, never runs the credential-generating local bootstrap,
and removes its containers and volumes even after a failed assertion. A Docker
command error or an unexpected response fails the calling workflow.
"""

import argparse
import json
import os
import secrets
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "docker/application"


def check_components(plugins: list, theme: dict, versions: dict) -> None:
    """Require the locked plugins and theme to be active in the actual store."""
    expected = {
        "woocommerce": versions["WOOCOMMERCE_VERSION"],
        "wp-graphql": versions["WPGRAPHQL_VERSION"],
        "wp-graphql-woocommerce": versions["WPGRAPHQL_WOOCOMMERCE_VERSION"],
    }
    active = {
        row["name"]: row["version"] for row in plugins if row["status"] == "active"
    }
    if active != expected:
        raise ValueError(f"Unexpected active plugins: {active}, expected {expected}")
    if theme["status"] != "active" or theme["version"] != versions["THEME_VERSION"]:
        raise ValueError("Twenty Twenty-Four is inactive or has the wrong version")
    print("Verified active plugins:", active, "and theme:", theme["version"])


def check_endpoints(rest: dict, graphql: dict) -> None:
    """Reject error pages and HTTP 200 GraphQL responses with partial errors."""
    if rest.get("namespace") != "wc/v3" or "/wc/v3/products" not in rest.get(
        "routes", {}
    ):
        raise ValueError("WooCommerce REST product routes are missing")
    if graphql.get("errors") or not isinstance(
        graphql["data"]["products"]["nodes"], list
    ):
        raise ValueError("WooCommerce GraphQL products query failed")


def check_stack(config: dict, project: str, image: str) -> None:
    """Reject the wrong image or shared storage before any container starts.

    Check the merged Compose model. A later change to the base file or
    override must never silently test a different image or write to wp-data.
    """
    site = config["services"]["wordpress"]
    if site["image"] != image or site.get("pull_policy") != "never":
        raise ValueError("WordPress must use the specified local image without pulling")
    for name in ("wordpress", "wpcli"):
        mounts = config["services"][name]["volumes"]
        if (
            len(mounts) != 1
            or mounts[0]["type"] != "volume"
            or (mounts[0]["source"], mounts[0]["target"])
            != ("application", "/var/www/html")
        ):
            raise ValueError(f"{name} must use the isolated application volume")
    volume = config["volumes"]["application"]
    if (
        volume["name"] != project + "_application"
        or volume.get("external")
        or volume.get("driver_opts")
    ):
        raise ValueError("Refusing shared WordPress storage")


def verify(image: str) -> None:
    """Boot the specified local image, initialize a blank site and probe it."""
    project = "wc-check-" + secrets.token_hex(10)
    versions_file = PACKAGE / "versions.env"
    versions = dict(
        line.split("=", 1)
        for line in versions_file.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    )
    # An explicit env file bypasses checkout-local .env. Port zero requests
    # ephemeral loopback ports even when another checkout owns 8080 or 3306.
    env = dict(
        os.environ,
        CHECK_IMAGE=image,
        STACK_BIND_PREFIX="127.0.0.1:",
        WP_PORT="0",
        MYSQL_HOST_PORT="0",
        CHECK_DB_PASSWORD=secrets.token_hex(24),
        CHECK_ROOT_PASSWORD=secrets.token_hex(24),
    )
    command = [
        "docker",
        "compose",
        "--project-name",
        project,
        "--env-file",
        str(versions_file),
        "-f",
        "docker-compose.wp.yml",
        "-f",
        str(PACKAGE / "compose.yml"),
    ]

    def compose(*args, stdin=None):
        return subprocess.check_output(
            [*command, *args], cwd=ROOT, env=env, text=True, input=stdin, timeout=240
        ).strip()

    def wp(*args, stdin=None):
        return compose(
            "run", "--rm", "--no-deps", "-T", "wpcli", "wp", *args, stdin=stdin
        )

    def site(*args):
        return compose("exec", "-T", "wordpress", *args)

    check_stack(json.loads(compose("config", "--format", "json")), project, image)

    print(f"Checking {image} in {project}", flush=True)
    try:
        compose("up", "-d", "--wait", "--wait-timeout", "150", "wordpress")
        if wp("core", "version") != versions["WORDPRESS_VERSION"]:
            raise ValueError("Unexpected WordPress core version")
        # Pass the ephemeral password through stdin, never through argv or logs.
        wp(
            "core",
            "install",
            "--url=http://localhost",
            "--title=Image check",
            "--admin_user=imagecheck",
            "--admin_email=check@example.invalid",
            "--skip-email",
            "--prompt=admin_password",
            stdin=secrets.token_hex(24) + "\n",
        )
        wp("theme", "activate", "twentytwentyfour")
        wp("rewrite", "structure", "/%postname%/")
        for plugin in ("woocommerce", "wp-graphql", "wp-graphql-woocommerce"):
            wp("plugin", "activate", plugin)
        check_components(
            json.loads(wp("plugin", "list", "--skip-update-check", "--format=json")),
            json.loads(wp("theme", "get", "twentytwentyfour", "--format=json")),
            versions,
        )
        curl = ["curl", "-fsS", "--max-time", "15"]
        check_endpoints(
            json.loads(site(*curl, "http://localhost/wp-json/wc/v3")),
            json.loads(
                site(
                    *curl,
                    "--json",
                    '{"query":"{ products(first: 1) { nodes { id } } }"}',
                    "http://localhost/graphql",
                )
            ),
        )
        site("sha256sum", "--check", "--quiet", "/opt/application/files.sha256")
        print("Verified served files, WooCommerce REST and GraphQL readiness.")
    finally:
        compose("down", "--volumes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", help="Local Docker image to verify without pulling")
    verify(parser.parse_args().image)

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
from contextlib import contextmanager
from pathlib import Path

# The verifier can run from outside the checkout with only the standard library.
ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "docker/dev/application"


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


@contextmanager
def packaged_store(image: str, *, staging: bool = False, on_removed=None):
    """Own one isolated deployment until its caller finishes using it.

    Yield the WP-CLI helper and connection details in memory. The Phase 1
    caller exits immediately. Staging can configure the shop before teardown.
    The optional on_removed callback records successful Compose cleanup even
    when startup or validation raised an error.
    """
    project = ("wc-staging-" if staging else "wc-check-") + secrets.token_hex(10)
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
        "docker/shared/compose.application.yml",
    ]

    if staging:
        command.extend(["-f", "docker/devops/environments/staging/compose.yml"])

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

    model = json.loads(compose("config", "--format", "json"))
    check_stack(model, project, image)
    if staging:
        check_staging(model, project)

    def port(service, target):
        address = compose("port", service, target)
        host, _, number = address.rpartition(":")
        if host != "127.0.0.1" or not 1 <= int(number) <= 65535:
            raise ValueError("Expected a published loopback port")
        return number

    print(f"Checking {image} in {project}", flush=True)
    try:
        # Staging has already pulled all three images. Never rebuild or
        # resolve another application tag during deployment.
        options = ["--pull", "never", "--no-build"] if staging else []
        compose("up", "-d", "--wait", "--wait-timeout", "150", *options, "wordpress")
        url = "http://localhost"
        admin = "imagecheck"
        password = secrets.token_hex(24)
        runtime = {}
        if staging:
            # Compare the running container to the local image resolved by
            # digest. Docker's local ID may differ from the registry digest.
            running = compose("ps", "-q", "wordpress")
            image_id = subprocess.check_output(
                ["docker", "image", "inspect", "--format", "{{.Id}}", image],
                text=True,
                timeout=30,
            ).strip()
            actual = subprocess.check_output(
                ["docker", "container", "inspect", "--format", "{{.Image}}", running],
                text=True,
                timeout=30,
            ).strip()
            if not image_id or image_id != actual:
                raise ValueError("Running container identity differs from candidate")
            admin = "staging_admin"
            wp_port = port("wordpress", "80")
            url = f"http://127.0.0.1:{wp_port}"
            runtime = dict(
                API_ENV="staging",
                WP_PORT=wp_port,
                DB_PORT=port("db", "3306"),
                DB_HOST="127.0.0.1",
                DB_DATABASE="wc_staging",
                DB_USER="staging",
                DB_PASSWORD=env["CHECK_DB_PASSWORD"],
                DB_TABLE_PREFIX="wp_",
                WP_ADMIN_USER=admin,
                UI_ADMIN_USERNAME=admin,
                UI_ADMIN_PASSWORD=password,
                COMPOSE_PROJECT_NAME=project,
            )
        if wp("core", "version") != versions["WORDPRESS_VERSION"]:
            raise ValueError("Unexpected WordPress core version")
        # Pass the ephemeral password through stdin, never through argv or logs.
        wp(
            "core",
            "install",
            f"--url={url}",
            "--title=Image check",
            f"--admin_user={admin}",
            "--admin_email=check@example.invalid",
            "--skip-email",
            "--prompt=admin_password",
            stdin=password + "\n",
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
        if staging:
            curl.extend(["-H", f"Host: 127.0.0.1:{wp_port}"])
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
        yield wp, runtime
    finally:
        compose("down", "--volumes")
        if on_removed:
            on_removed()
        print(f"Removed {project} and its volumes.", flush=True)


def check_staging(model: dict, project: str) -> None:
    """Reject shared storage, external ports or a build before Compose starts."""
    services = model["services"]
    if set(services) != {"db", "wordpress", "wpcli"} or set(model["volumes"]) != {
        "application",
        "staging_db",
    }:
        raise ValueError("Unexpected Staging services or volumes")
    db = services["db"]
    mounts = db.get("volumes", [])
    volume = model["volumes"]["staging_db"]
    if (
        len(mounts) != 1
        or mounts[0]["type"] != "volume"
        or mounts[0]["source"] != "staging_db"
        or mounts[0]["target"] != "/var/lib/mysql"
        or volume["name"] != project + "_staging_db"
        or volume.get("external")
        or volume.get("driver_opts")
        or db["environment"]["MYSQL_DATABASE"] != "wc_staging"
        or db["environment"]["MYSQL_USER"] != "staging"
    ):
        raise ValueError("Staging requires project-owned database storage")
    network = model["networks"]["default"]
    if network.get("external") or network["name"] != project + "_default":
        raise ValueError("Staging requires an isolated network")
    for name in ("wordpress", "wpcli"):
        settings = services[name]["environment"]
        if (
            settings["WORDPRESS_DB_HOST"],
            settings["WORDPRESS_DB_NAME"],
            settings["WORDPRESS_DB_USER"],
        ) != ("db:3306", "wc_staging", "staging"):
            raise ValueError("Unexpected Staging database target")
    for service in services.values():
        if (
            "build" in service
            or service.get("network_mode")
            or set(service["networks"]) != {"default"}
        ):
            raise ValueError("Unexpected build or network in Staging")
        for binding in service.get("ports", []):
            if binding.get("host_ip") != "127.0.0.1" or binding.get(
                "published"
            ) not in (None, "0"):
                raise ValueError("Staging requires ephemeral loopback ports")


def verify(image: str) -> None:
    """Run the original one-shot Phase 1 verification and immediately clean up."""
    with packaged_store(image):
        pass


def main(argv: list[str] | None = None) -> int:
    """Verify one image and return zero only after successful teardown.

    With no argument list, parse the caller's command line. Let argparse
    handle usage errors and propagate verification or cleanup failures to CI.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", help="Local Docker image to verify without pulling")
    verify(parser.parse_args(argv).image)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

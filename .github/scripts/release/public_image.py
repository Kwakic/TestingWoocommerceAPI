"""Check a local Docker image against the reviewed public WooCommerce build.

Run 'python .github/scripts/release/public_image.py IMAGE' to inspect fingerprints
during dependency review. Never update the allowlist from CI automatically.
"""

import hashlib
import json
import subprocess
import sys
import tarfile
from tempfile import TemporaryFile

# The pinned WordPress base, two packaging steps and public files were reviewed
# together. Hash paths and bytes separately per layer so deletion in a later
# layer cannot conceal an earlier copy. Docker timestamps vary between builds.
APPROVED = {
    "metadata": "3f8fae5f8bef369704b003088f2024cc66606009ae50eabe3f473e15ac1fece0",
    "inputs": "c695df065b9a8e0f2543cbaea18c0892d5067fe5dd73e30ecc4df979fb94b650",
    "distribution": "309c2f6de241cd26d79f6ad9d5d3f8ba5b509d75d966d75bbca5044191d23c44",
}


def fingerprint(value):
    """Give the same public content the same fingerprint regardless of file order."""
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def layer_fingerprint(stream):
    """Read the added layer without extracting untrusted paths onto the runner."""
    files = {}
    with tarfile.open(fileobj=stream, mode="r|*") as layer:
        for item in layer:
            if item.isdir():
                continue
            if not item.isfile() or item.name in files:
                raise ValueError("Unexpected application layer entry")
            files[item.name] = hashlib.file_digest(
                layer.extractfile(item), "sha256"
            ).hexdigest()
    return fingerprint(files)


def inspect_image(image):
    """Return labels and fingerprints without logging file contents or image history."""
    with TemporaryFile() as output:
        subprocess.run(
            ["docker", "save", image],
            stdout=output,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        output.seek(0)
        with tarfile.open(fileobj=output) as archive:
            (manifest,) = json.load(archive.extractfile("manifest.json"))
            config = json.load(archive.extractfile(manifest["Config"]))
            labels = config["config"].pop("Labels", None)
            config.pop("created", None)
            for entry in config["history"]:
                entry.pop("created", None)
            # Retain all upstream layer IDs, environment, commands and history.
            # The final two layers are compared by content below instead.
            del config["rootfs"]["diff_ids"][-2:]
            inputs, distribution = manifest["Layers"][-2:]
            return labels, {
                "metadata": fingerprint(config),
                "inputs": layer_fingerprint(archive.extractfile(inputs)),
                "distribution": layer_fingerprint(archive.extractfile(distribution)),
            }


def verify_public_image(image, repository, sha):
    """Reject unreviewed content or extra labels before Docker receives a GHCR token."""
    labels, actual = inspect_image(image)
    if (
        labels
        != {
            "org.opencontainers.image.source": f"https://github.com/{repository}",
            "org.opencontainers.image.revision": sha,
            "org.opencontainers.image.description": "WooCommerce release candidate with WordPress, WPGraphQL and WooGraphQL for automated Staging validation. Production approval is separate.",
        }
        or actual != APPROVED
    ):
        raise ValueError("Unreviewed public image")


if __name__ == "__main__":
    _, hashes = inspect_image(sys.argv[1])
    print(json.dumps(hashes, indent=2))
    sys.exit(0 if hashes == APPROVED else 1)

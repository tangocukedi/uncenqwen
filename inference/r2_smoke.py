"""Check private object access without exposing the signed URL."""

import argparse
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from uuid import UUID
from xml.etree import ElementTree

from inference.r2 import R2Storage
from inference.smoke import save_png

MAX_IMAGE_BYTES = 8 * 1024 * 1024


def verify_private_download(storage: R2Storage, job_id: UUID, output: Path) -> None:
    try:
        with urlopen(storage.unsigned_image_url(job_id), timeout=15) as response:
            raise RuntimeError(f"Unsigned R2 request unexpectedly returned HTTP {response.status}.")
    except HTTPError as error:
        with error:
            denied = error.code in (401, 403)
            if error.code == 400:
                try:
                    details = ElementTree.fromstring(error.read(4096))
                    code = details.findtext("Code") or ""
                    message = (details.findtext("Message") or "").lower()
                except ElementTree.ParseError:
                    code, message = "", ""
                # R2 can reject unsigned S3 GETs with an authentication-related 400.
                denied = code == "InvalidArgument" and "auth" in message
        if not denied:
            raise RuntimeError(f"Unsigned R2 request returned HTTP {error.code}.") from None
    except (URLError, TimeoutError):
        raise RuntimeError("Unsigned R2 request could not be verified.") from None

    download_image(storage, job_id, output)


def download_image(storage: R2Storage, job_id: UUID, output: Path) -> None:
    if output.exists():
        raise FileExistsError(f"Choose an unused output path: {output}")
    try:
        with urlopen(storage.presign_image(job_id), timeout=15) as response:
            png = response.read(MAX_IMAGE_BYTES + 1)
    except HTTPError as error:
        error.close()
        raise RuntimeError(f"Presigned R2 download returned HTTP {error.code}.") from None
    except (URLError, TimeoutError):
        raise RuntimeError("Presigned R2 download could not be completed.") from None
    if len(png) > MAX_IMAGE_BYTES:
        raise ValueError("Presigned R2 download exceeded the smoke test size limit.")
    save_png(png, output)


def main() -> None:
    parser = argparse.ArgumentParser(description="Download an existing R2 image by job ID.")
    parser.add_argument("job_id", type=UUID)
    parser.add_argument("--output", type=Path, default=Path("artifacts/smoke-r2.png"))
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    download_image(R2Storage.from_env(), args.job_id, args.output)
    print(f"Saved {args.output}")


if __name__ == "__main__":
    main()

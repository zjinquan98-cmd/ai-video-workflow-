import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
spec_path = SKILL_DIR / "tools" / "kling_asset_recovery.py"
import importlib.util
spec = importlib.util.spec_from_file_location("test_kling_asset_recovery", spec_path)
ASSET = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ASSET)


class FakeResponse:
    def __init__(self, payload=b"fake-mp4", content_type="video/mp4", url="https://cdn.example/video.mp4"):
        self.payload = payload
        self.offset = 0
        self.headers = {"Content-Type": content_type, "Content-Length": str(len(payload))}
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def geturl(self):
        return self.url

    def read(self, size):
        chunk = self.payload[self.offset:self.offset + size]
        self.offset += len(chunk)
        return chunk


class FakeOpener:
    def __init__(self, response):
        self.response = response
        self.request = None

    def open(self, request, timeout):
        self.request = request
        return self.response


def _public_dns(*args, **kwargs):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]


def _valid_probe(*args, **kwargs):
    return type("Completed", (), {
        "stdout": json.dumps({
            "format": {"format_name": "mov,mp4,m4a,3gp,3g2,mj2", "duration": "10.0"},
            "streams": [{"codec_type": "video", "width": 1920, "height": 1080, "duration": "10.0"}],
        }),
        "stderr": "", "returncode": 0,
    })()


class URLValidationTests(unittest.TestCase):
    def test_rejects_http_credentials_private_ip_and_local_names(self):
        for url in (
            "http://cdn.example/video.mp4",
            "https://user:secret@cdn.example/video.mp4",
            "https://127.0.0.1/video.mp4",
            "https://localhost/video.mp4",
            "https://cdn.example:8443/video.mp4",
        ):
            with self.subTest(url=url), self.assertRaises(ASSET.AssetRecoveryError):
                ASSET._validate_public_https_url(url)

    def test_rejects_dns_that_resolves_to_private_address(self):
        with patch.object(ASSET.socket, "getaddrinfo", return_value=[
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.4", 443))
        ]):
            with self.assertRaisesRegex(ASSET.AssetRecoveryError, "public IP"):
                ASSET._validate_public_https_url("https://cdn.example/video.mp4")

    def test_redirect_handler_rejects_private_destination(self):
        handler = ASSET._SafeRedirectHandler()
        with patch.object(ASSET.socket, "getaddrinfo", return_value=[
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))
        ]):
            with self.assertRaises(ASSET.AssetRecoveryError):
                handler.redirect_request(None, None, 302, "Found", {}, "https://private.example/video.mp4")


    def test_https_handler_pins_socket_to_validated_ip_and_keeps_tls_hostname(self):
        handler = ASSET._PinnedHTTPSHandler()
        raw_socket = object()
        wrapped_socket = object()
        context = type("TLSContext", (), {})()
        context.wrap_socket = lambda sock, server_hostname: (
            self.assertIs(sock, raw_socket),
            self.assertEqual(server_hostname, "cdn.example"),
            wrapped_socket,
        )[-1]

        def open_with_factory(factory, request, **kwargs):
            kwargs.pop("check_hostname", None)
            return factory("cdn.example", timeout=7, **kwargs)

        with patch.object(ASSET.socket, "getaddrinfo", return_value=[
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))
        ]) as dns, patch.object(handler, "do_open", side_effect=open_with_factory):
            connection = handler.https_open(ASSET.Request("https://cdn.example/video.mp4"))
        connection._context = context
        with patch.object(ASSET.socket, "create_connection", return_value=raw_socket) as connect:
            connection.connect()
        connect.assert_called_once_with(
            ("93.184.216.34", 443), 7, None)
        dns.assert_called_once()
        self.assertIs(connection.sock, wrapped_socket)

class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.dns = patch.object(ASSET.socket, "getaddrinfo", side_effect=_public_dns)
        self.dns.start()
        self.addCleanup(self.dns.stop)

    def test_downloads_hashes_probes_and_writes_provenance_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "shot-001.mp4"
            response = FakeResponse(b"valid-video-bytes")
            opener = FakeOpener(response)
            with patch.object(ASSET, "build_opener", return_value=opener), \
                 patch.object(ASSET.subprocess, "run", side_effect=_valid_probe):
                result = ASSET.download_verified_video(
                    "https://cdn.example/video.mp4", destination,
                    provenance={"plan_hash": "a" * 64, "shot_id": "S001"},
                )
            import hashlib
            self.assertEqual(destination.read_bytes(), b"valid-video-bytes")
            self.assertEqual(result["sha256"], hashlib.sha256(b"valid-video-bytes").hexdigest())
            self.assertEqual(result["media"]["width"], 1920)
            manifest = json.loads(Path(result["manifest_path"]).read_text())
            self.assertEqual(manifest["provenance"]["shot_id"], "S001")
            self.assertEqual(manifest["sha256"], result["sha256"])
            self.assertIsNone(opener.request.get_header("Authorization"))
            self.assertEqual(oct(destination.stat().st_mode & 0o777), "0o600")
            self.assertEqual(oct(Path(result["manifest_path"]).stat().st_mode & 0o777), "0o600")

    def test_process_crash_between_publication_links_never_exposes_video_without_sidecar(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "shot.mp4"
            original_link = ASSET.os.link
            calls = 0

            def crash_after_first_link(*args, **kwargs):
                nonlocal calls
                calls += 1
                if calls == 3:
                    raise SystemExit("simulated abrupt process termination")
                return original_link(*args, **kwargs)

            with (
                patch.object(ASSET, "build_opener", return_value=FakeOpener(FakeResponse())),
                patch.object(ASSET.subprocess, "run", side_effect=_valid_probe),
                patch.object(ASSET.os, "link", side_effect=crash_after_first_link),
            ):
                with self.assertRaisesRegex(SystemExit, "simulated abrupt"):
                    ASSET.download_verified_video(
                        "https://cdn.example/video.mp4", destination,
                        provenance={"plan_hash": "a" * 64, "shot_id": "S001"},
                    )

            sidecar = Path(str(destination) + ".asset.json")
            self.assertFalse(destination.exists())
            self.assertTrue(sidecar.is_file())
            record = json.loads(sidecar.read_text())
            self.assertEqual(record["file_name"], destination.name)
            self.assertEqual(record["sha256"], __import__("hashlib").sha256(b"fake-mp4").hexdigest())
            self.assertTrue((Path(tmp) / ".shot.mp4.txn.json").exists())

            # Retry must verify and clean only the interrupted transaction.
            with (
                patch.object(ASSET, "build_opener", return_value=FakeOpener(FakeResponse(b"retry-video"))),
                patch.object(ASSET.subprocess, "run", side_effect=_valid_probe),
            ):
                recovered = ASSET.download_verified_video(
                    "https://cdn.example/video.mp4", destination,
                    provenance={"plan_hash": "a" * 64, "shot_id": "S001"},
                )
            self.assertEqual(destination.read_bytes(), b"retry-video")
            self.assertTrue(Path(recovered["manifest_path"]).is_file())
            self.assertFalse((Path(tmp) / ".shot.mp4.txn.json").exists())

    def test_failed_sidecar_rollback_retains_journal_for_next_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "shot.mp4"
            original_link = ASSET.os.link
            original_unlink = ASSET.os.unlink
            link_calls = 0

            def fail_video_link(*args, **kwargs):
                nonlocal link_calls
                link_calls += 1
                if link_calls == 3:
                    raise OSError("simulated video link failure")
                return original_link(*args, **kwargs)

            def fail_sidecar_rollback(name, *args, **kwargs):
                if name == "shot.mp4.asset.json":
                    raise PermissionError("simulated sidecar rollback failure")
                return original_unlink(name, *args, **kwargs)

            with (
                patch.object(ASSET, "build_opener", return_value=FakeOpener(FakeResponse())),
                patch.object(ASSET.subprocess, "run", side_effect=_valid_probe),
                patch.object(ASSET.os, "link", side_effect=fail_video_link),
                patch.object(ASSET.os, "unlink", side_effect=fail_sidecar_rollback),
            ):
                with self.assertRaisesRegex(OSError, "video link failure"):
                    ASSET.download_verified_video("https://cdn.example/video.mp4", destination, provenance={})
            journal = Path(tmp) / ".shot.mp4.txn.json"
            sidecar = Path(str(destination) + ".asset.json")
            self.assertTrue(journal.is_file())
            self.assertTrue(sidecar.is_file())
            self.assertFalse(destination.exists())

            with (
                patch.object(ASSET, "build_opener", return_value=FakeOpener(FakeResponse(b"retry-after-rollback"))),
                patch.object(ASSET.subprocess, "run", side_effect=_valid_probe),
            ):
                ASSET.download_verified_video("https://cdn.example/video.mp4", destination, provenance={})
            self.assertEqual(destination.read_bytes(), b"retry-after-rollback")
            self.assertFalse(journal.exists())

    def test_recovery_preserves_complete_hash_matched_pair(self):
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            directory_fd = os.open(tmp, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            self.addCleanup(os.close, directory_fd)
            video = b"complete-video"
            manifest = b"{\"sha256\":\"bound\"}"
            token = "a" * 24
            video_name = "shot.mp4"
            manifest_name = video_name + ".asset.json"
            video_temp = "." + video_name + "." + token + ".part"
            manifest_temp = "." + video_name + ".mp4.asset.json." + token + ".part"
            (Path(tmp) / video_name).write_bytes(video)
            (Path(tmp) / manifest_name).write_bytes(manifest)
            (Path(tmp) / video_temp).write_bytes(b"temp-video")
            (Path(tmp) / manifest_temp).write_bytes(b"temp-manifest")
            journal = {
                "schema_version": 1, "video_name": video_name, "manifest_name": manifest_name,
                "token": token, "video_temp": video_temp, "manifest_temp": manifest_temp,
                "video_sha256": hashlib.sha256(video).hexdigest(),
                "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
            }
            (Path(tmp) / (". " + video_name + ".txn.json").replace(". ", ".")).write_text(json.dumps(journal))
            (Path(tmp) / (". " + video_name + ".txn.json").replace(". ", ".")).chmod(0o600)
            ASSET._recover_publication(directory_fd, video_name)
            self.assertEqual((Path(tmp) / video_name).read_bytes(), video)
            self.assertEqual((Path(tmp) / manifest_name).read_bytes(), manifest)
            self.assertFalse((Path(tmp) / (". " + video_name + ".txn.json").replace(". ", ".")).exists())
            self.assertFalse((Path(tmp) / video_temp).exists())
            self.assertFalse((Path(tmp) / manifest_temp).exists())

    def test_recovery_rejects_fifo_journal_and_asset_without_blocking(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory_fd = os.open(tmp, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            self.addCleanup(os.close, directory_fd)
            journal = Path(tmp) / ".shot.mp4.txn.json"
            os.mkfifo(journal, 0o600)
            with self.assertRaisesRegex(ASSET.AssetRecoveryError, "journal ownership|type"):
                ASSET._recover_publication(directory_fd, "shot.mp4")
            journal.unlink()
            asset = Path(tmp) / "asset.fifo"
            os.mkfifo(asset, 0o600)
            with self.assertRaisesRegex(ASSET.AssetRecoveryError, "non-regular asset"):
                ASSET._hash_regular_at(directory_fd, asset.name)

    def test_rejects_malformed_publication_journal_without_deleting_unknown_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "shot.mp4"
            journal = Path(tmp) / ".shot.mp4.txn.json"
            journal.write_text('{"schema_version":1,"unexpected":true}')
            journal.chmod(0o600)
            with self.assertRaisesRegex(ASSET.AssetRecoveryError, "malformed|schema"):
                ASSET.download_verified_video(
                    "https://cdn.example/video.mp4", destination, provenance={}
                )
            self.assertTrue(journal.exists())
            self.assertFalse(destination.exists())

    def test_rejects_existing_video_or_sidecar_without_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "shot.mp4"
            destination.write_bytes(b"existing")
            with self.assertRaisesRegex(ASSET.AssetRecoveryError, "already exists"):
                ASSET.download_verified_video(
                    "https://cdn.example/video.mp4", destination, provenance={}
                )
            self.assertEqual(destination.read_bytes(), b"existing")

    def test_rejects_symlinked_output_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "real"
            real.mkdir()
            alias = root / "alias"
            alias.symlink_to(real, target_is_directory=True)
            with patch.object(ASSET, "build_opener") as opener:
                with self.assertRaises(OSError):
                    ASSET.download_verified_video(
                        "https://cdn.example/video.mp4", alias / "shot.mp4", provenance={}
                    )
                opener.assert_not_called()

    def test_rejects_html_response_and_leaves_no_partial_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "shot.mp4"
            with patch.object(ASSET, "build_opener", return_value=FakeOpener(
                FakeResponse(b"<html>not a video</html>", "text/html")
            )):
                with self.assertRaisesRegex(ASSET.AssetRecoveryError, "media type"):
                    ASSET.download_verified_video(
                        "https://cdn.example/video.mp4", destination, provenance={}
                    )
            self.assertFalse(destination.exists())
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_rejects_content_length_mismatch_and_cleans_partial(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "shot.mp4"
            response = FakeResponse(b"short")
            response.headers["Content-Length"] = "500"
            with patch.object(ASSET, "build_opener", return_value=FakeOpener(response)):
                with self.assertRaisesRegex(ASSET.AssetRecoveryError, "does not match"):
                    ASSET.download_verified_video(
                        "https://cdn.example/video.mp4", destination, provenance={}
                    )
            self.assertFalse(destination.exists())
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_rejects_media_duration_mismatch_with_provider_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "shot.mp4"
            wrong_probe = type("Completed", (), {
                "stdout": json.dumps({
                    "format": {"format_name": "mov,mp4,m4a,3gp,3g2,mj2", "duration": "3.0"},
                    "streams": [{"codec_type": "video", "width": 1920, "height": 1080}],
                }),
                "stderr": "", "returncode": 0,
            })()
            with patch.object(ASSET, "build_opener", return_value=FakeOpener(FakeResponse())), \
                 patch.object(ASSET.subprocess, "run", return_value=wrong_probe):
                with self.assertRaisesRegex(ASSET.AssetRecoveryError, "does not match provider task metadata"):
                    ASSET.download_verified_video(
                        "https://cdn.example/video.mp4", destination,
                        provenance={"actual_duration": "10"},
                    )
            self.assertFalse(destination.exists())
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_ffprobe_failure_leaves_no_published_asset(self):
        with tempfile.TemporaryDirectory() as tmp:
            destination = Path(tmp) / "shot.mp4"
            with patch.object(ASSET, "build_opener", return_value=FakeOpener(FakeResponse())), \
                 patch.object(ASSET.subprocess, "run", side_effect=FileNotFoundError("ffprobe")):
                with self.assertRaisesRegex(ASSET.AssetRecoveryError, "ffprobe"):
                    ASSET.download_verified_video(
                        "https://cdn.example/video.mp4", destination, provenance={}
                    )
            self.assertFalse(destination.exists())
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()

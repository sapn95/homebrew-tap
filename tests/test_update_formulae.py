"""The updater, run against a GitHub that lives in memory.

The script writes Ruby that `brew` executes on other people's machines and
pushes it to `main` with nobody reading it first, so what it does with each
kind of answer is pinned here. Nothing in this file touches the network: the
one function that does, `request`, is replaced for every test, and the formulae
are written to a temporary directory.

Standard library only, like the script, so the command is the same everywhere:

    python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import os
import tarfile
import tempfile
import textwrap
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "update_formulae.py"
spec = importlib.util.spec_from_file_location("update_formulae", SCRIPT)
upd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upd)

OWNER = "example"
PLATFORMS = ("macos-arm64", "linux-x86_64")
# What a project's own copy of its formula carries before anybody could know
# the real checksum: a number that belongs to no file.
STALE = {platform: "0" * 64 for platform in PLATFORMS}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def asset_url(repo: str, tag: str, platform: str) -> str:
    return f"https://github.com/{OWNER}/{repo}/releases/download/{tag}/{repo}-{platform}.tar.gz"


def source_url(repo: str, tag: str) -> str:
    return f"https://github.com/{OWNER}/{repo}/archive/refs/tags/{tag}.tar.gz"


def asset_formula(repo: str, tag: str, sums: dict[str, str], install: str = "bin.install") -> str:
    """The first shape: a version line, then a url and a sha256 per platform."""
    return textwrap.dedent(f"""\
        class Thing < Formula
          desc "A thing"
          homepage "https://github.com/{OWNER}/{repo}"
          version "{tag.lstrip("v")}"

          on_macos do
            url "{asset_url(repo, tag, "macos-arm64")}"
            sha256 "{sums["macos-arm64"]}"
          end

          on_linux do
            url "{asset_url(repo, tag, "linux-x86_64")}"
            sha256 "{sums["linux-x86_64"]}"
          end

          def install
            {install} "{repo}"
          end
        end
        """)


def source_formula(repo: str, tag: str, checksum: str) -> str:
    """The second shape: no version line, one url and sha256 for the source tarball."""
    return textwrap.dedent(f"""\
        class Thing < Formula
          desc "A thing"
          homepage "https://github.com/{OWNER}/{repo}"
          url "{source_url(repo, tag)}"
          sha256 "{checksum}"
          head "https://github.com/{OWNER}/{repo}.git", branch: "main"

          def install
            bin.install "{repo}"
          end
        end
        """)


def tarball(top: str, members: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, text in members.items():
            data = text.encode()
            info = tarfile.TarInfo(f"{top}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def http_error(url: str, code: int, reason: str) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(url, code, reason, None, None)


class FakeGitHub:
    """Answers the three requests the updater makes: latest release, asset, source tarball."""

    def __init__(self) -> None:
        self.latest: dict[str, str | Exception] = {}
        self.files: dict[str, bytes] = {}

    def release(self, repo: str, tag: str, members: dict[str, str] | None = None) -> None:
        """Publish `tag`: an asset per platform and the source tarball, with `members` in it."""
        self.latest[repo] = tag
        for platform in PLATFORMS:
            url = asset_url(repo, tag, platform)
            self.files[url] = f"the {tag} build of {repo} for {platform}".encode()
        inside = {"README.md": f"{repo} {tag}\n", **(members or {})}
        self.files[source_url(repo, tag)] = tarball(f"{repo}-{tag.lstrip('v')}", inside)

    def sums(self, repo: str, tag: str) -> dict[str, str]:
        return {platform: sha(self.files[asset_url(repo, tag, platform)]) for platform in PLATFORMS}

    def request(self, url: str, *, binary: bool = False):
        if url.startswith(upd.API):
            repo = url.removeprefix(f"{upd.API}/repos/{OWNER}/").removesuffix("/releases/latest")
            answer = self.latest.get(repo)
            if answer is None:
                raise http_error(url, 404, "Not Found")
            if isinstance(answer, Exception):
                raise answer
            return {"tag_name": answer}
        if url not in self.files:
            raise http_error(url, 404, "Not Found")
        return self.files[url]


class UpdaterTest(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.formulae = Path(scratch.name) / "Formula"
        self.formulae.mkdir()
        self.output = Path(scratch.name) / "github-output"
        self.github = FakeGitHub()
        for patch in (
            mock.patch.object(upd, "FORMULA_DIR", self.formulae),
            mock.patch.object(upd, "request", self.github.request),
            mock.patch.dict(os.environ, {"GITHUB_OUTPUT": str(self.output)}),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def tap(self, repo: str, text: str) -> Path:
        path = self.formulae / f"{repo}.rb"
        path.write_text(text)
        return path

    def tap_at(self, repo: str, tag: str, install: str = "bin.install") -> Path:
        """A formula in the tap that is correct for `tag`, which is also published."""
        self.github.release(repo, tag)
        return self.tap(repo, asset_formula(repo, tag, self.github.sums(repo, tag), install))

    def run_updater(self) -> tuple[int, str, str]:
        """One run: the exit code, what was printed, and what the workflow was told."""
        self.output.write_text("")
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            code = upd.main()
        return code, printed.getvalue(), self.output.read_text()


class NewRelease(UpdaterTest):
    def test_a_new_release_moves_the_version_every_url_and_every_checksum(self) -> None:
        path = self.tap_at("thing", "v1.0.0")
        self.github.release("thing", "v1.1.0")

        code, printed, output = self.run_updater()

        fresh = self.github.sums("thing", "v1.1.0")
        self.assertEqual(path.read_text(), asset_formula("thing", "v1.1.0", fresh))
        self.assertEqual((code, output), (0, "changed=true\n"))
        self.assertIn("thing.rb: v1.0.0 to v1.1.0", printed)

    def test_a_source_tarball_formula_gets_the_checksum_of_the_new_tarball(self) -> None:
        self.github.release("thing", "v0.1.0")
        old = sha(self.github.files[source_url("thing", "v0.1.0")])
        path = self.tap("thing", source_formula("thing", "v0.1.0", old))
        self.github.release("thing", "v0.2.0")

        code, _, output = self.run_updater()

        new = sha(self.github.files[source_url("thing", "v0.2.0")])
        self.assertNotEqual(old, new)
        self.assertEqual(path.read_text(), source_formula("thing", "v0.2.0", new))
        self.assertEqual((code, output), (0, "changed=true\n"))

    def test_a_formula_that_is_current_is_not_written_and_nothing_is_reported(self) -> None:
        path = self.tap_at("thing", "v1.0.0")
        before = path.read_text()
        written = path.stat().st_mtime_ns

        code, printed, output = self.run_updater()

        self.assertEqual(path.read_text(), before)
        self.assertEqual(path.stat().st_mtime_ns, written)
        self.assertEqual((code, output), (0, "changed=false\n"))
        self.assertIn("thing.rb: already at v1.0.0", printed)

    def test_a_project_without_a_release_is_not_a_failure(self) -> None:
        path = self.tap_at("thing", "v1.0.0")
        before = path.read_text()
        del self.github.latest["thing"]

        code, printed, output = self.run_updater()

        self.assertEqual(path.read_text(), before)
        self.assertEqual((code, output), (0, "changed=false\n"))
        self.assertIn("has no releases yet", printed)

    def test_a_formula_with_nothing_to_follow_is_skipped(self) -> None:
        elsewhere = self.tap("elsewhere", 'class Elsewhere < Formula\n  desc "No project"\nend\n')
        head_only = self.tap(
            "headonly",
            "class Headonly < Formula\n"
            f'  homepage "https://github.com/{OWNER}/headonly"\n'
            f'  head "https://github.com/{OWNER}/headonly.git", branch: "main"\n'
            "end\n",
        )
        before = (elsewhere.read_text(), head_only.read_text())

        code, printed, output = self.run_updater()

        self.assertEqual((elsewhere.read_text(), head_only.read_text()), before)
        self.assertEqual((code, output), (0, "changed=false\n"))
        self.assertIn("elsewhere.rb: no github repository in it, skipped", printed)
        self.assertIn("headonly.rb: no tag in its urls, skipped", printed)


class Failures(UpdaterTest):
    def test_a_missing_asset_leaves_the_formula_alone_and_fails_the_run(self) -> None:
        path = self.tap_at("thing", "v1.0.0")
        before = path.read_text()
        self.github.release("thing", "v1.1.0")
        del self.github.files[asset_url("thing", "v1.1.0", "linux-x86_64")]

        code, printed, output = self.run_updater()

        self.assertEqual(path.read_text(), before)
        self.assertEqual((code, output), (1, "changed=false\n"))
        self.assertIn("thing.rb: v1.0.0 to v1.1.0 failed, left alone", printed)

    def test_an_api_error_leaves_the_formula_alone_and_fails_the_run(self) -> None:
        path = self.tap_at("thing", "v1.0.0")
        before = path.read_text()
        self.github.latest["thing"] = http_error("releases/latest", 504, "Gateway Time-out")

        code, printed, output = self.run_updater()

        self.assertEqual(path.read_text(), before)
        self.assertEqual((code, output), (1, "changed=false\n"))
        self.assertIn(f"thing.rb: could not ask {OWNER}/thing", printed)

    def test_a_url_without_a_checksum_under_it_is_refused(self) -> None:
        self.github.release("thing", "v1.0.0")
        text = source_formula("thing", "v1.0.0", "0" * 64).replace(f'  sha256 "{"0" * 64}"\n', "")
        path = self.tap("thing", text)

        code, printed, _ = self.run_updater()

        self.assertEqual(path.read_text(), text)
        self.assertEqual(code, 1)
        self.assertIn("a url had no sha256 line after it", printed)

    def test_one_formula_that_fails_does_not_keep_the_others_from_being_written(self) -> None:
        # The workflow commits what was written when `changed` is true, so the
        # report has to be there, and true, even though the run failed.
        stuck = self.tap_at("another", "v2.0.0")
        before = stuck.read_text()
        self.github.release("another", "v2.1.0")
        del self.github.files[asset_url("another", "v2.1.0", "macos-arm64")]
        moving = self.tap_at("thing", "v1.0.0")
        self.github.release("thing", "v1.1.0")

        code, _, output = self.run_updater()

        self.assertEqual(stuck.read_text(), before)
        fresh = self.github.sums("thing", "v1.1.0")
        self.assertEqual(moving.read_text(), asset_formula("thing", "v1.1.0", fresh))
        self.assertEqual((code, output), (1, "changed=true\n"))

    def test_a_project_that_cannot_be_asked_does_not_stop_the_others(self) -> None:
        # The other way to fail: before there is a tag to move to, on a path of
        # its own through the loop. The workflow relies on this one as well.
        stuck = self.tap_at("another", "v2.0.0")
        before = stuck.read_text()
        self.github.latest["another"] = http_error("releases/latest", 504, "Gateway Time-out")
        moving = self.tap_at("thing", "v1.0.0")
        self.github.release("thing", "v1.1.0")

        code, printed, output = self.run_updater()

        self.assertIn(f"another.rb: could not ask {OWNER}/another", printed)
        self.assertEqual(stuck.read_text(), before)
        fresh = self.github.sums("thing", "v1.1.0")
        self.assertEqual(moving.read_text(), asset_formula("thing", "v1.1.0", fresh))
        self.assertEqual((code, output), (1, "changed=true\n"))


class ProjectCopy(UpdaterTest):
    """The formula a project carries for itself inside the release's own tarball."""

    def test_the_body_comes_from_the_project_and_the_checksums_from_the_downloads(self) -> None:
        # The copy inside a release names either the release before it or the
        # release itself, and in both cases its checksums are not the real ones.
        for named in ("v1.0.0", "v1.1.0"):
            with self.subTest(copy_names=named):
                path = self.tap_at("thing", "v1.0.0", install="bin.install")
                copy = asset_formula("thing", named, STALE, install="libexec.install")
                self.github.release("thing", "v1.1.0", {"Formula/thing.rb": copy})

                code, printed, output = self.run_updater()

                fresh = self.github.sums("thing", "v1.1.0")
                self.assertEqual(
                    path.read_text(),
                    asset_formula("thing", "v1.1.0", fresh, install="libexec.install"),
                )
                self.assertEqual((code, output), (0, "changed=true\n"))
                self.assertIn("formula from the project", printed)

    def test_a_new_body_reaches_a_formula_whose_url_is_already_current(self) -> None:
        self.github.release("thing", "v1.0.0")
        sums = self.github.sums("thing", "v1.0.0")
        path = self.tap("thing", asset_formula("thing", "v1.0.0", sums, install="bin.install"))
        copy = asset_formula("thing", "v1.0.0", sums, install="libexec.install")
        self.github.release("thing", "v1.0.0", {"Formula/thing.rb": copy})

        code, _, output = self.run_updater()

        self.assertEqual(path.read_text(), copy)
        self.assertEqual((code, output), (0, "changed=true\n"))

    def test_a_copy_that_installs_head_only_does_not_replace_the_body(self) -> None:
        path = self.tap_at("thing", "v1.0.0")
        head_only = (
            "class Thing < Formula\n"
            f'  head "https://github.com/{OWNER}/thing.git", branch: "main"\n'
            "end\n"
        )
        self.github.release("thing", "v1.1.0", {"Formula/thing.rb": head_only})

        code, printed, _ = self.run_updater()

        fresh = self.github.sums("thing", "v1.1.0")
        self.assertEqual(path.read_text(), asset_formula("thing", "v1.1.0", fresh))
        self.assertEqual(code, 0)
        self.assertIn("installs head only, keeping this body", printed)

    def test_only_the_formula_directory_at_the_top_of_the_tarball_is_read(self) -> None:
        path = self.tap_at("thing", "v1.0.0")
        decoy = asset_formula("thing", "v1.0.0", STALE, install="system")
        self.github.release(
            "thing",
            "v1.1.0",
            {
                "vendor/Formula/thing.rb": decoy,
                "Formula/thing.rb/nested": decoy,
                "Formula/other.rb": decoy,
                "docs/thing.rb": decoy,
                "thing.rb": decoy,
            },
        )

        code, _, _ = self.run_updater()

        fresh = self.github.sums("thing", "v1.1.0")
        self.assertEqual(path.read_text(), asset_formula("thing", "v1.1.0", fresh))
        self.assertEqual(code, 0)


class ReplacedFile(UpdaterTest):
    """A checksum changes together with its url, or not at all."""

    def test_an_asset_replaced_under_the_pinned_tag_is_not_pinned_again(self) -> None:
        path = self.tap_at("thing", "v1.0.0")
        before = path.read_text()
        url = asset_url("thing", "v1.0.0", "macos-arm64")
        was = sha(self.github.files[url])
        self.github.files[url] = b"uploaded over the published asset"

        code, printed, output = self.run_updater()

        self.assertEqual(path.read_text(), before)
        self.assertEqual((code, output), (1, "changed=false\n"))
        self.assertIn("thing.rb: v1.0.0 to v1.0.0 failed, left alone", printed)
        self.assertIn("thing-macos-arm64.tar.gz is no longer the file this tap pinned", printed)
        # Both numbers, so that whoever reads the red run can tell which is which.
        self.assertIn(f"sha256 was {was}", printed)
        self.assertIn(f"the download has {sha(self.github.files[url])}", printed)

    def test_a_source_tarball_that_changed_under_its_tag_is_not_pinned_again(self) -> None:
        self.github.release("thing", "v0.1.0")
        url = source_url("thing", "v0.1.0")
        path = self.tap("thing", source_formula("thing", "v0.1.0", sha(self.github.files[url])))
        before = path.read_text()
        self.github.files[url] = tarball("thing-0.1.0", {"README.md": "the tag was moved\n"})

        code, printed, output = self.run_updater()

        self.assertEqual(path.read_text(), before)
        self.assertEqual((code, output), (1, "changed=false\n"))
        self.assertIn("v0.1.0.tar.gz is no longer the file this tap pinned", printed)

    def test_a_new_body_does_not_carry_a_replaced_file_in_with_it(self) -> None:
        # The project's copy is a reason to write the formula again under an
        # unchanged tag. It is not a reason to accept other bytes under it.
        path = self.tap_at("thing", "v1.0.0", install="bin.install")
        before = path.read_text()
        sums = self.github.sums("thing", "v1.0.0")
        copy = asset_formula("thing", "v1.0.0", sums, install="libexec.install")
        self.github.release("thing", "v1.0.0", {"Formula/thing.rb": copy})
        self.github.files[asset_url("thing", "v1.0.0", "linux-x86_64")] = b"not what was published"

        code, _, output = self.run_updater()

        self.assertEqual(path.read_text(), before)
        self.assertEqual((code, output), (1, "changed=false\n"))

    def test_a_replaced_file_is_refused_when_the_copy_in_the_release_trails_it(self) -> None:
        # The usual state of a formula here: the tap is on the newest release,
        # and the copy inside that release still names the one before it.
        self.github.release("thing", "v1.0.0")
        trailing = asset_formula("thing", "v1.0.0", STALE)
        self.github.release("thing", "v1.1.0", {"Formula/thing.rb": trailing})
        current = asset_formula("thing", "v1.1.0", self.github.sums("thing", "v1.1.0"))
        path = self.tap("thing", current)

        code, _, output = self.run_updater()

        self.assertEqual(path.read_text(), current)
        self.assertEqual((code, output), (0, "changed=false\n"))

        self.github.files[asset_url("thing", "v1.1.0", "macos-arm64")] = b"replaced"

        code, printed, output = self.run_updater()

        self.assertEqual(path.read_text(), current)
        self.assertEqual((code, output), (1, "changed=false\n"))
        self.assertIn("thing-macos-arm64.tar.gz is no longer the file this tap pinned", printed)

    def test_the_formula_next_to_a_refused_one_still_moves(self) -> None:
        refused = self.tap_at("another", "v2.0.0")
        before = refused.read_text()
        self.github.files[asset_url("another", "v2.0.0", "macos-arm64")] = b"replaced"
        moving = self.tap_at("thing", "v1.0.0")
        self.github.release("thing", "v1.1.0")

        code, _, output = self.run_updater()

        self.assertEqual(refused.read_text(), before)
        fresh = self.github.sums("thing", "v1.1.0")
        self.assertEqual(moving.read_text(), asset_formula("thing", "v1.1.0", fresh))
        self.assertEqual((code, output), (1, "changed=true\n"))


class Pinned(unittest.TestCase):
    def test_each_url_is_paired_with_the_checksum_under_it(self) -> None:
        sums = {"macos-arm64": "a" * 64, "linux-x86_64": "b" * 64}
        self.assertEqual(
            upd.pinned(asset_formula("thing", "v1.0.0", sums)),
            {
                asset_url("thing", "v1.0.0", "macos-arm64"): "a" * 64,
                asset_url("thing", "v1.0.0", "linux-x86_64"): "b" * 64,
            },
        )

    def test_a_checksum_belongs_to_one_url_only(self) -> None:
        text = (
            f'  url "{source_url("thing", "v1.0.0")}"\n'
            f'  sha256 "{"a" * 64}"\n'
            "  resource do\n"
            f'    sha256 "{"b" * 64}"\n'
            "  end\n"
        )
        self.assertEqual(upd.pinned(text), {source_url("thing", "v1.0.0"): "a" * 64})


if __name__ == "__main__":
    unittest.main()

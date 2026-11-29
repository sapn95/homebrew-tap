# frozen_string_literal: true

# This is the formula; sapn95/homebrew-tap carries a copy of it so that
# `brew install sapn95/tap/tokendealer` works. The tap's hourly updater takes
# this file out of whichever release is newest, points its urls at that
# release and writes each sha256 from the archive it downloaded.
#
# The checksums below are therefore not to be trusted, and nobody installs from
# here: a checksum cannot be written before the tag it belongs to exists, so
# the copy of this file inside a release names the archives without knowing
# their sums.
class Tokendealer < Formula
  desc "Knows what each coding-assistant subscription has left, keeps work and private apart"
  homepage "https://github.com/sapn95/tokendealer"
  version "0.3.0"
  license "MIT"

  on_macos do
    on_arm do
      url "https://github.com/sapn95/tokendealer/releases/download/v0.3.0/tokendealer-v0.3.0-aarch64-apple-darwin.tar.gz"
      sha256 "7b53cdda0c6acd8fc137fc1a76e98de75fbb3ffe9fd85cc6623c7423ea425b74"
    end
    on_intel do
      url "https://github.com/sapn95/tokendealer/releases/download/v0.3.0/tokendealer-v0.3.0-x86_64-apple-darwin.tar.gz"
      sha256 "eda1f74673e1bebd72939bad039898c5506b28f23c7c64ed980a135441945bab"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/sapn95/tokendealer/releases/download/v0.3.0/tokendealer-v0.3.0-aarch64-unknown-linux-musl.tar.gz"
      sha256 "b5f22e07dec413814cc16678ceeb5ab92b616745754457753c05f81d344d4a11"
    end
    on_intel do
      url "https://github.com/sapn95/tokendealer/releases/download/v0.3.0/tokendealer-v0.3.0-x86_64-unknown-linux-musl.tar.gz"
      sha256 "4a57efc82f2dc859bf226d9fd488aee12bab7cad318818571453c906f07dc24e"
    end
  end

  def install
    bin.install "tokendealer"
  end

  test do
    assert_match(/^tokendealer \d+\.\d+\.\d+$/, shell_output("#{bin}/tokendealer --version"))
  end
end

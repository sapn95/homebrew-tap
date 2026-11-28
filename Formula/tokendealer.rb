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
  version "0.2.0"
  license "MIT"

  on_macos do
    on_arm do
      url "https://github.com/sapn95/tokendealer/releases/download/v0.2.0/tokendealer-v0.2.0-aarch64-apple-darwin.tar.gz"
      sha256 "9daf4f1bcaa2f4217b11577d61e04e70b5ca82cded65d303e4fb15ae47286b3d"
    end
    on_intel do
      url "https://github.com/sapn95/tokendealer/releases/download/v0.2.0/tokendealer-v0.2.0-x86_64-apple-darwin.tar.gz"
      sha256 "38f59c43b7a93d357580b1faa30ace3e5217f2f2da842011200ac6f85f6558a3"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/sapn95/tokendealer/releases/download/v0.2.0/tokendealer-v0.2.0-aarch64-unknown-linux-musl.tar.gz"
      sha256 "25fbea279a206010290a1c702f20b12aa19d607a0a53c834665ac382e31e7814"
    end
    on_intel do
      url "https://github.com/sapn95/tokendealer/releases/download/v0.2.0/tokendealer-v0.2.0-x86_64-unknown-linux-musl.tar.gz"
      sha256 "62eda0d7dcfa9ee352f078566010358a4064155ad68e8494c6fa8f96c8ed59c0"
    end
  end

  def install
    bin.install "tokendealer"
  end

  test do
    assert_match(/^tokendealer \d+\.\d+\.\d+$/, shell_output("#{bin}/tokendealer --version"))
  end
end

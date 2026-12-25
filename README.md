# homebrew-tap

Homebrew formulae for my own tools.

```bash
brew install sapn95/tap/git-tidy
```

| Formula                                              | What it is                                                              |
| ---------------------------------------------------- | ----------------------------------------------------------------------- |
| [bib](https://github.com/sapn95/browser-in-a-box)    | Real, unmanaged browser in a box: a Linux container or a macOS VM       |
| [git-tidy](https://github.com/sapn95/git-tidy)       | Keep a directory full of git checkouts clean: sync, prune, clean, sweep |
| [pfadi](https://github.com/sapn95/pfadi)             | macOS file browser with an address bar you can click into and type      |
| [tokendealer](https://github.com/sapn95/tokendealer) | Knows what each coding-assistant subscription has left                  |
| [zyt](https://github.com/sapn95/zyt)                 | Hammerspoon time tracker that knows work from private                   |

The tap keeps itself current. A scheduled workflow here,
[`update-formulae.yml`](.github/workflows/update-formulae.yml), asks each
project for its newest release, takes the formula that release carries for
itself where it has a usable one, and writes the urls and the checksums from
the files it downloaded.

It is scheduled every hour, but GitHub starts a scheduled workflow when it has
room, which for this one has been a few times a day. A new release therefore
reaches `brew upgrade` after some hours, or at once when the workflow is
started by hand.

## Why `main` takes direct pushes

`main` here has **no branch protection beyond a ruleset refusing deletion and
force-push**, and that is deliberate rather than an oversight. Please read this
before switching it back on.

The updater commits straight to `main` with the Actions token. It cannot go
through a pull request instead, and the reason is GitHub's own loop prevention:

- A pull request created with the Actions token **triggers no workflows**, so
  the required status checks never report and the pull request can never be
  merged. Eleven of them piled up unmerged before this was understood.
- The token is not an administrator, so it cannot bypass them.
- A bypass actor for the GitHub Actions app is the documented answer and is
  **org-only**. On a personal repository the API refuses it: *"Actor GitHub
  Actions integration must be part of the ruleset source or owner
  organization."*

What protection bought was review, and nobody reviews a machine-written
checksum. What it cost was every release needing somebody to press a button,
and the updater going red for having done its job.

Three things stand in its place:

- **`ruby -c` over every formula runs inside the update job, before the push.**
  It has to be there: a push made with the Actions token triggers no workflows
  either, so `ci.yml` cannot be the gate on what that job writes, however
  `main` is protected.
- **The ruleset still refuses deletion and force-push**, which binds the
  updater exactly as much as it binds anybody.
- **A checksum changes only together with its url.** When the file behind a url
  the tap already pins is no longer the one it pinned, the updater leaves that
  formula alone and its run goes red, naming the file and both checksums. The
  next release clears that by itself. A file that was replaced on purpose is
  corrected in the formula by hand; the message names the first one only, and
  the release page lists the checksum of every asset. A formula added by hand
  needs its real checksums from the start, for the same reason.

Turning classic protection back on does not break anything visibly — it stops
the updater, quietly, and the tap falls behind until somebody notices that
`brew upgrade` has not moved in a while.

## Development

The updater in [`scripts/update_formulae.py`](scripts/update_formulae.py) has
tests. They run it against a GitHub that lives in memory and need nothing but
Python:

```bash
python3 -m unittest discover -s tests -v
```

CI runs them on every pull request, next to `ruff`, `ruby -c` over every
formula and the workflow linters; [`ci.yml`](.github/workflows/ci.yml) has the
commands.

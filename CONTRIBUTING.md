# Contributing

Repository collaborators with write access can create branches and pull requests. Start `feat/<description>` from `develop`, then open a pull request into `develop`. At least one other collaborator must approve it.

The creator owns a feature branch and makes its direct commits. Other collaborators should open a pull request into that feature branch instead of pushing to it. This ownership rule is a team convention and is not enforced by GitHub.

To release, create `release/vMAJOR.MINOR.PATCH` from `master`. Open a pull request from `develop` into the release branch and obtain one approval; merge it with a merge commit. Do not commit directly to release branches. Confirm the release contains the intended changes, then open a pull request into `master` and merge it with squash. One approval is required. Merging publishes the matching Git tag and GitHub Release; check the Publish release workflow if publication fails. Rerun it to retry. Versions must be unique. Release branches should not introduce changes absent from `develop`; merge any necessary fixes into `develop` first.

Existing branches remain available. For a new pull request, create a correctly named feature branch from `develop` and bring over the required commits.

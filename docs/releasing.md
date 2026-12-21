# Releases and verification

AgentPilot is experimental. Use an explicit version and release notes that describe what was tested and what is still incomplete. Do not call an untested platform or installation path verified. The Python package version lives in `pyproject.toml`; use a matching `v`-prefixed Git tag for a release, and never move an existing tag.

1. Open a pull request with the version, changelog, documentation and release candidate. Run the complete Linux and macOS Python matrix, JavaScript component checks and Windows launcher workflow. Protect the target branch with the `Verifier` check and the Windows launcher check after confirming their exact GitHub check names. A workflow file alone does not configure branch protection.
2. Test the proposed installer on each platform claimed in the release notes. Check setup, local pairing, model chat, permissions and failure handling. Record operating system, model and test limitations. An already configured machine is not a clean-install test.
3. After review and passing checks on the exact release commit, create its version tag and a GitHub release with notes, known limitations and links to source. Pin installers to that immutable commit; publish Pages changes only after the referenced commit is public. Confirm downloads and the deployed page afterward.
4. Keep local model downloads, user data access and agent actions subject to explicit consent. Never place pairing codes or credentials in release assets or URLs.

If a release candidate fails, fix it and test a new commit. Do not silently replace a published version or report sampled Ollama process memory as a reliable per-model peak.

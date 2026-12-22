# Human review and resume: deployment preparation

## Candidate behavior

The local experimental comparison pauses the synthetic transaction-review fixture when the model repeats an immediate conflicting decision after one recheck. The review presents the synthetic evidence and lets the user keep the previous decision and confirm, or approve the proposed change and resume. Review expires after five minutes, cancellation releases the waiting runner, and a unique review ID prevents stale decisions from being applied. The review endpoint requires the local companion's normal token and origin checks. Normal supervised browser action approvals are unchanged.

Results identify human assistance, exclude cases requiring review from unassisted scoring, and label elapsed time as including review time. This only applies to the isolated practice fixture; it does not establish general-purpose task recovery or reliable autonomous decision-making.

## Evidence and limitations

On this configured macOS machine, a local UI test using Qwen 3.5 4B reached `Confirmed B29 | hold` after a human test chose keep and confirm. The comparison was restricted to the transaction fixture for this test. Gemma 3 270M was unavailable for the vision task. A separate Qwen test approving the proposed release resumed and reached `Confirmed B29 | release`, correctly scored as a failed, human-assisted result. These are limited synthetic tests, not a clean-install or cross-platform verification.

An additional direct runner test with the same Qwen model completed the invoice, note, and queue fixtures unassisted in three actions each. These were individual runs, not a general reliability measurement. After merging GitHub main at `730e03e`, a Qwen test again reached `Confirmed B29 | hold` with an explicit synthetic human correction. Reconciled commit `a142f49` passed 163 Python tests with one skipped, JavaScript checks, compilation and whitespace checks on macOS with Python 3.14.6. This note was updated afterward; the release matrix has not yet run against the resulting commit.

## Before publication

- Recheck that GitHub main has not advanced since reconciliation with `730e03e`; do not merge or overwrite unrelated work. The reconciled branch currently contains a broad set of prior experimental work, not only human review.
- Review the complete release diff, run the Linux/macOS verification matrix and Windows launcher checks on the exact candidate commit, and investigate failures.
- Establish the next version and immutable tag after checking the actual public tags. Prepare accurate release notes and obtain review; do not move an existing tag.
- Verify installer behavior on each claimed platform. The website currently pins an earlier companion, so publish the companion first, then prepare a separate website pin update and test the live pairing flow.
- Obtain approval before publishing, downloading dependencies or installer archives, or deploying any website change.

---
title: Scheduled OAuth probe identity
requirements: [FR-6, BR-6, TQ-5]
owner: Team High 16
date: 2026-11-28
status: inbox
---

The Actions probe checks both the Google account subject and its YouTube channel against the dedicated grant. A mismatch prevents the run from recording verified coverage. The existing Desktop client JSON identifies the application. The dedicated read-only consent supplies the grant. See the [provisioning guide](../../docs/testing/test-and-ci-guide.md#provision-the-dedicated-account-once).

Related: [[oauth-testing-mode]] [[second-brain-method]]

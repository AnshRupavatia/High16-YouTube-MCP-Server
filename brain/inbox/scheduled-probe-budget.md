---
title: Scheduled probe quota evidence
requirements: [FR-7, BR-6, TQ-6]
owner: Team High 16
date: 2026-11-28
status: inbox
---

The probe uses a temporary ledger with no search allocation and at most two general units. It makes a channel lookup and retries at most once. The result artifact reports the number of attempts on success and excludes identifiers and tokens. See the [provider ADR](../../docs/adr/0002-provider-auth-quota.md).

Related: [[youtube-quota-and-cache]] [[second-brain-method]]

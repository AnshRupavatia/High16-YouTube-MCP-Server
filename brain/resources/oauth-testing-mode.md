---
title: Google OAuth Testing mode
requirements: [FR-6, IR-3, NFR-10, BR-3]
status: distilled
---

Use a Google Desktop app client in one Cloud project. An External app in Testing requires the intended account on the test-user list. Google limits refresh-token lifetime to seven days for the YouTube scopes in this flow. Keep the downloaded client configuration outside the repository and store refresh tokens in the OS credential store.

Use PKCE S256 and a random state with an IPv4 loopback callback. Start with OpenID and read-only YouTube access. For a locally approved playlist, ask for fresh desktop consent with the YouTube write scope and verify the same Google subject and YouTube channel before storing the grant.

Sources: [Google Desktop OAuth](https://developers.google.com/identity/protocols/oauth2/native-app), [Google OAuth token expiration](https://developers.google.com/identity/protocols/oauth2#expiration).

Related: [[playlist-confirmation-and-constraints]]

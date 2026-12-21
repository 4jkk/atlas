# Privacy and network access

Atlas has no first-party telemetry, analytics, or crash-reporting integration.
It uses local or self-hosted inference by preference. Loopback HTTP is supported;
remote model requests require HTTPS and explicit opt-in. Model HTTP requests
ignore environment proxies and do not follow redirects.

## Expected network requests

| Feature | Destination and transmitted data |
| --- | --- |
| Chat, tools and reviews | Configured inference endpoint receives prompts, conversation context and applicable tool results. |
| Google sign-in and refresh | Google authorization, token and identity endpoints receive OAuth data. Sign-in uses PKCE and a loopback callback. |
| Google tools and reviews | Google Gmail, Calendar, Tasks and People endpoints receive authenticated API queries. Selected results may be sent to the model. |
| Web search | Bing receives search queries through DDGS. |
| Web fetch | Requested public HTTP(S) sites, with public-address checks and bounded redirects. |
| Optional browser | Chromium visits approved public sites and can load their resources. A fresh context blocks service workers and WebSockets. Background networking, sync and crash reporting are disabled through launch flags. |
| Terminal | Sandboxed Linux commands have networking disabled. Approved unrestricted commands can access the network. |
| Installation and updates | uv downloads dependencies and Chromium installation downloads browser binaries when requested. |

The OAuth desktop client is injected during release packaging. It is public to
recipients of the wheel; the protected OS keyring stores user tokens. Keep
maintainer configuration outside Git. Local chat history, memories and briefings
are sensitive data. Use OS account isolation and disk encryption.

Run `uv audit --locked` before release and after updating dependencies. This checks
known advisories for locked packages; it does not verify every dependency's
behavior or establish an absence of vulnerabilities. Review new dependencies
and network destinations before adding them. Third-party websites, model
providers, browser binaries and OS services have their own data handling.

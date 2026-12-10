# Atlas v1 release checklist

## Implemented

- [x] Stream assistant replies and restore saved conversations on restart.
- [x] Clear the visible transcript with `/clear` and keep conversation context.
- [x] Select and copy transcript text and click the chat to refocus the input.
- [x] Show the provider, deployment, live clock, and hourly weather in the sidebar.

## Before release

- [ ] Verify a clean installation and first launch using the documented model endpoint settings and weather configuration.
- [ ] Run a live chat smoke test for streaming, Markdown, model identity, and provider errors.
- [ ] Exercise search, time, calculator, and shell confirmation flows, including approval and cancellation.
- [ ] Verify history across restart, long-chat summaries, and behavior when storage is unavailable.
- [ ] Check keyboard and mouse behavior, clipboard support, and layout in the terminals v1 will support.
- [ ] Run Atlas for at least an hour with live weather enabled and verify refresh and offline behavior.
- [ ] Document setup, command usage, local data storage, and troubleshooting. Tag and package the release after the smoke tests pass.

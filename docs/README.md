# Model Landscape documentation

These guides are plain Markdown and render directly on GitHub. Start from the
[project README](../README.md) for the overview and quickstarts.

## Get started

- [Get started](getting_started.md): first-time setup for the app, the SDK on
  its own, and the end-to-end tutorial.
- [Deploy to a workspace](deploy.md): bundle targets, variables, refresh
  compute, and validation.
- [Deploy into an existing app](existing_app.md): for workspaces where the
  operator cannot manage the app's `sql_warehouse` resource.

## The app

- [Architecture](architecture.md): refresh pipeline, control-plane tables,
  drift and performance computation, and incidents.
- [Product architecture](product_architecture.md): package boundaries and the
  SDK artifact contract the app reads.
- [Design: native Data Quality Monitoring backend](design/native-dqm-backend.md):
  proposal to read native monitor profile and drift tables by default.
- [Decisions: native Data Quality Monitoring backend](design/native-dqm-decisions.md):
  options and recommendations for the design's open questions.
- [Development history](development-history.md)

## The Lens SDK

- [Lens SDK guide](lens.md): install, extras, usage, and framework support.
- [Concepts](concepts.md): the data-plus-figure panel model, panel registry,
  and tag conventions.
- [Panel gallery](gallery.md): a rendered example of every panel.
- [API reference](api.md): signatures and arguments for every public function.

## Reference

- [Changelog](changelog.md)
- [Releasing](releasing.md): how to cut a `vX.Y.Z` GitHub Release.
- [Intro deck](intro-deck.html): a self-contained HTML slide deck. Download it
  and open it in a browser; GitHub shows the source rather than the slides.

## Status

The `model-landscape` package (app plus Lens SDK) is at `0.3.0` (alpha). Panel JSON schemas are versioned
(`schema_version: "1"`) and considered stable; the Python API may evolve
before 1.0.

## Editing these docs

Link between pages with relative `.md` paths. `api.md` and `gallery.md` are
generated; see [DEVELOPMENT.md](../DEVELOPMENT.md#documentation) for how to
regenerate them.

# Changelog

All notable changes to Lightly**Studio** Serve will be documented in this file. The package
releases on its own cadence, so it keeps its own changelog; the root `CHANGELOG.md` is
LightlyStudio's.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

### Changed

### Deprecated

### Removed

### Fixed

### Security

## \[0.3.0\] - 2026-12-08

### Added

- `serve` and `create_app` accept `labeling_model`, to serve a labeling model with or without an embedder.

## \[0.2.0\] - 2026-11-18

### Added

- Python 3.15 support.
- Add `LabelingModel`, the base class for your own model that labels images in the
  LightlyStudio GUI, with the `ModelTask` and `PredictedAnnotation` types.

### Removed

- BREAKING: Dropped Python 3.9 and 3.10 support. Upgrade to Python 3.11–3.15.

## \[0.1.2\] - 2026-10-07

### Added

- Add the conformance kit, `lightly-studio-serve conformance <url>`. It checks any
  server that claims to speak the protocol, reports one outcome per capability, and needs no
  dataset.

## \[0.1.1\] - 2026-09-21

### Added

- Add `serve`, which runs an embedder over HTTP or HTTPS with an optional bearer token and a
  ceiling on the request body size.

## \[0.1.0\] - 2026-09-11

### Added

- Add the embedder base classes and the embedding types LightlyStudio uses to talk to your
  model. The HTTP server is not implemented yet, so this release cannot serve a model.


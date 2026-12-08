# Marketplace submission checklist

Guidance checked on December 8, 2026.

Since Home Assistant 2026.11, HACS is built into Home Assistant as the
**Marketplace** (**Settings > Marketplace**). The Marketplace reads the same
catalog that HACS used, kept in [hacs/default](https://github.com/hacs/default),
and the same root `hacs.json`. Getting listed still means a pull request to
`hacs/default`. Users on Home Assistant 2026.10 and older keep using HACS, which
reads the same catalog.

- [How the Marketplace works](https://contributors.home-assistant.io/marketplace/how-it-works/)
- [Get into the catalog](https://contributors.home-assistant.io/marketplace/guides/catalog/)
- [Validation checks](https://contributors.home-assistant.io/marketplace/reference/validation/)
- [Integration categories](https://contributors.home-assistant.io/core/integrations/categories/)

## Catalog prerequisites

| Requirement | Status |
| --- | --- |
| One integration under `custom_components/sphero_r2d2_ble` | Done |
| `manifest.json` with `domain`, `documentation`, `issue_tracker`, `codeowners`, `name`, `version` | Done |
| `manifest.json` `categories` (1-3 known values; optional, warns when missing) | `media_entertainment` |
| `brand/icon.png` (or brands-repository images) | Done, 256x256 PNG |
| Root `hacs.json` with at least `name` | Done (`homeassistant: 2026.3.0`) |
| Repository description, topics, issues enabled, README | Done |
| Not archived | Done |
| HACS action passing without `ignore` | Validate workflow, `HACS validation` job |
| Hassfest passing | Validate workflow, `Hassfest` job |
| Full GitHub release (a tag alone is not enough) | Publish for each version |
| Owner or major contributor submits | Repository owner |

Not accepted in the catalog: integrations that only test an alpha or beta of a
core integration, or that replace a core integration. This integration does
neither.

## Licensing note

See `THIRD_PARTY_NOTICES.md`. The BLE command logic was translated from
`r2d2_ha_tiny.ino` in
[h311m4n000/HA-Control-Sphero-R2D2](https://github.com/h311m4n000/HA-Control-Sphero-R2D2),
which still had no license file as of December 8, 2026. The catalog has no
license requirement, but redistributing derived code through the Marketplace
reaches far more users. Asking the upstream author to add a license, or for
written permission, before submitting is recommended.

## Submitting to hacs/default

1. Confirm the latest release on `main` passed every Validate job, and that it
   installs from **Settings > Marketplace** as a custom repository.
2. From your **personal** GitHub account (not an organization), fork
   `hacs/default` and create a branch from `master`. Do not edit `master`.
3. Add `"FutureGUIs/sphero_r2d2_ble"` to the `integration` file in
   case-insensitive alphabetical order: after
   `fustom/ariston-remotethermo-home-assistant-v3` and before
   `futuretense/keymaster` (re-check against the current file).
4. Open the PR and leave "Allow edits by maintainers" on.
5. Fill in the PR template completely and truthfully: the checklist, a link to
   the latest release, a link to a passing HACS action run without `ignore`, and a
   link to a passing Hassfest run. Do not request reviews from individuals.
6. Wait. Review can take months. If the PR is set to draft, fix the issues and
   mark it ready again.

After the PR is merged, the repository appears in the Marketplace after the next
scheduled catalog scan.
